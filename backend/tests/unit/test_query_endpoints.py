import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.conversation import Conversation, ConversationMessage
from app.models.user import User
from app.services.rag.pipeline import INSUFFICIENT_CONTEXT_ANSWER, RAGResult, SourceCitation
from app.services.retrieval.retriever import RetrievedChunk


@pytest.fixture
def mock_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="testuser@vaultrag.io",
        password_hash="hashed_pw",
        role="user",
        is_active=True,
    )


@pytest.mark.asyncio
async def test_unauthenticated_query_returns_401() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/v1/query", json={"query": "Hello"})
        assert response.status_code == 401


@pytest.mark.asyncio
async def test_authenticated_query_success(mock_user: User) -> None:
    app.dependency_overrides[get_current_user] = lambda: mock_user

    mock_rag_result = RAGResult(
        query_id="q-123",
        answer="Employees receive 15 days of annual leave.",
        confidence_score=95,
        is_refusal=False,
        sources=[
            SourceCitation(
                document_id="d-1",
                document_filename="hr.pdf",
                chunk_index=0,
                page_number=1,
                relevance_score=0.9,
            )
        ],
        retrieval_metadata={"strategy": "hybrid", "chunks_retrieved": 1},
    )

    with (
        patch("app.api.v1.query.rag_pipeline.execute", new_callable=AsyncMock) as mock_exec,
        patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
    ):
        mock_exec.return_value = mock_rag_result

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/query",
                json={
                    "query": "What is the annual leave policy?",
                    "options": {"top_k": 3, "retrieval_strategy": "hybrid"},
                },
            )

        assert response.status_code == 200
        data = response.json()
        assert data["query_id"] == "q-123"
        assert data["answer"] == "Employees receive 15 days of annual leave."
        assert data["confidence_score"] == 95
        assert data["is_refusal"] is False
        assert len(data["sources"]) == 1

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_sensitive_query_returns_refusal(mock_user: User) -> None:
    app.dependency_overrides[get_current_user] = lambda: mock_user

    mock_refusal_result = RAGResult(
        query_id="q-refusal",
        answer="This information is confidential. Please contact HR.",
        confidence_score=None,
        is_refusal=True,
        refusal_reason="SENSITIVE_DATA_QUERY",
        sources=[],
    )

    with (
        patch("app.api.v1.query.rag_pipeline.execute", new_callable=AsyncMock) as mock_exec,
        patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
    ):
        mock_exec.return_value = mock_refusal_result

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/query",
                json={"query": "How much does Alice earn?"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["is_refusal"] is True
        assert data["refusal_reason"] == "SENSITIVE_DATA_QUERY"
        assert data["confidence_score"] is None
        assert "confidential" in data["answer"].lower()

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_streaming_query_refusal(mock_user: User) -> None:
    app.dependency_overrides[get_current_user] = lambda: mock_user

    with patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/query/stream",
                json={"query": "What is Bob's salary?"},
            )

        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        body = response.text
        assert "event: refusal" in body
        assert "SENSITIVE_DATA_QUERY" in body

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_query_upstream_timeout_and_http_errors_return_504_and_502(mock_user: User) -> None:
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db

    try:
        with (
            patch("app.api.v1.query.rag_pipeline.execute", new_callable=AsyncMock) as mock_exec,
            patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
        ):
            mock_exec.side_effect = httpx.ReadTimeout("timeout")
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                timeout_resp = await client.post("/api/v1/query", json={"query": "Leave policy?"})
            assert timeout_resp.status_code == 504

            mock_exec.side_effect = httpx.ConnectError("down")
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                bad_gw_resp = await client.post("/api/v1/query", json={"query": "Leave policy?"})
            assert bad_gw_resp.status_code == 502
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_query_with_conversation_and_edit_prompt_validation(mock_user: User) -> None:
    conv_id = uuid.uuid4()
    msg1_id = uuid.uuid4()
    msg2_id = uuid.uuid4()
    now = datetime.now(UTC)

    conv = Conversation(
        id=conv_id,
        owner_id=mock_user.id,
        title="New chat",
        is_pinned=False,
        allowed_departments=["General"],
        created_at=now,
        updated_at=now,
    )
    msg1 = ConversationMessage(id=msg1_id, conversation_id=conv_id, role="user", content="Old prompt", created_at=now)
    msg2 = ConversationMessage(id=msg2_id, conversation_id=conv_id, role="user", content="Latest prompt", created_at=now)

    def _scalar_res(val: object) -> MagicMock:
        r = MagicMock()
        r.scalar_one_or_none.return_value = val
        return r

    def _scalars_res(items: list[object]) -> MagicMock:
        r = MagicMock()
        r.scalars.return_value.all.return_value = items
        return r

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db

    try:
        # 1. replace_message_id without conversation_id -> 400
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp_400 = await client.post(
                "/api/v1/query",
                json={"query": "Edited", "replace_message_id": str(msg1_id)},
            )
        assert resp_400.status_code == 400

        # 2. Editing a non-latest prompt -> 409
        mock_db.execute.side_effect = [_scalar_res(conv), _scalar_res(msg1), _scalar_res(msg2)]
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp_409 = await client.post(
                "/api/v1/query",
                json={"query": "Edited", "conversation_id": str(conv_id), "replace_message_id": str(msg1_id)},
            )
        assert resp_409.status_code == 409

        # 3. Editing latest prompt succeeds, passes prior history, and updates conversation title
        prior_user = ConversationMessage(id=uuid.uuid4(), conversation_id=conv_id, role="user", content="Parental leave?", is_refusal=False, created_at=now)
        mock_db.execute.side_effect = [_scalar_res(conv), _scalar_res(msg2), _scalar_res(msg2), _scalars_res([prior_user]), MagicMock()]
        mock_rag = RAGResult(
            query_id="q-edit",
            answer="Updated answer.",
            confidence_score=90,
            is_refusal=False,
            sources=[],
        )
        with (
            patch("app.api.v1.query.rag_pipeline.execute", new_callable=AsyncMock, return_value=mock_rag) as mock_exec,
            patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp_200 = await client.post(
                    "/api/v1/query",
                    json={"query": "New edited question?", "conversation_id": str(conv_id), "replace_message_id": str(msg2_id)},
                )
        assert resp_200.status_code == 200
        assert msg2.content == "New edited question?"
        assert mock_exec.call_args.kwargs["history"] == [("user", "Parental leave?")]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.security
@pytest.mark.asyncio
async def test_streaming_blocks_pii_or_placeholder_before_emitting_tokens(mock_user: User) -> None:
    doc_id = str(uuid.uuid4())
    chunks = [
        RetrievedChunk(
            chunk_id="c1",
            document_id=doc_id,
            chunk_index=0,
            text="Standard employee handbook section.",
            score=0.9,
        )
    ]
    mock_db = AsyncMock()
    lookup_res = MagicMock()
    lookup_res.all.return_value = [(uuid.UUID(doc_id), "handbook.pdf")]
    mock_db.execute.return_value = lookup_res

    async def _leaking_stream(_prompt: str) -> AsyncIterator[str]:
        yield "Employee SSN is 412-34-5678."

    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        with (
            patch("app.api.v1.query.retriever_service.retrieve_hybrid", new_callable=AsyncMock, return_value=chunks),
            patch("app.api.v1.query.ollama_service.generate_stream", side_effect=_leaking_stream),
            patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/api/v1/query/stream", json={"query": "Tell me about the handbook"})
        assert resp.status_code == 200
        body = resp.text
        assert "412-34-5678" not in body
        assert "event: token" not in body
        assert "event: refusal" in body
        assert '"finish_reason": "refusal"' in body
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_streaming_insufficient_context_and_error_handling(mock_user: User) -> None:
    mock_db = AsyncMock()
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        with (
            patch("app.api.v1.query.retriever_service.retrieve_semantic", new_callable=AsyncMock, return_value=[]),
            patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/api/v1/query/stream",
                    json={"query": "Unknown topic?", "options": {"retrieval_strategy": "semantic"}},
                )
        assert resp.status_code == 200
        assert INSUFFICIENT_CONTEXT_ANSWER in resp.text

        with (
            patch("app.api.v1.query.retriever_service.retrieve_keyword", new_callable=AsyncMock, side_effect=RuntimeError("es down")),
            patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                err_resp = await client.post(
                    "/api/v1/query/stream",
                    json={"query": "Keyword fail?", "options": {"retrieval_strategy": "keyword"}},
                )
        assert err_resp.status_code == 200
        assert "event: error" in err_resp.text
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_streaming_retry_does_not_append_remaining_uncorrected_stream(mock_user: User) -> None:
    doc_id = str(uuid.uuid4())
    chunks = [
        RetrievedChunk(
            chunk_id="c1",
            document_id=doc_id,
            chunk_index=0,
            text="A home office allowance of 400 USD is provided once every three years.",
            score=0.9,
        )
    ]
    mock_db = AsyncMock()
    lookup_res = MagicMock()
    lookup_res.all.return_value = [(uuid.UUID(doc_id), "handbook.pdf")]
    mock_db.execute.return_value = lookup_res

    async def _bad_then_extra_stream(_prompt: str) -> AsyncIterator[str]:
        yield "The home office allowance is 400 USD every 32 days. "
        yield "Extra trailing sentence from original stream."

    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        with (
            patch("app.api.v1.query.retriever_service.retrieve_hybrid", new_callable=AsyncMock, return_value=chunks),
            patch("app.api.v1.query.ollama_service.generate_stream", side_effect=_bad_then_extra_stream),
            patch(
                "app.api.v1.query.ollama_service.generate",
                new_callable=AsyncMock,
                return_value="A home office allowance of 400 USD is provided once every three years.",
            ),
            patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/api/v1/query/stream", json={"query": "How often is the home office allowance provided?"})
        assert resp.status_code == 200
        body = resp.text
        assert "event: replace" in body
        assert "A home office allowance of 400 USD is provided once every three years." in body
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_streaming_emits_tokens_incrementally_and_holds_split_placeholder(mock_user: User) -> None:
    doc_id = str(uuid.uuid4())
    chunks = [
        RetrievedChunk(
            chunk_id="c1",
            document_id=doc_id,
            chunk_index=0,
            text="Employees receive 15 days of annual leave.",
            score=0.9,
        )
    ]
    mock_db = AsyncMock()
    lookup_res = MagicMock()
    lookup_res.all.return_value = [(uuid.UUID(doc_id), "handbook.pdf")]
    mock_db.execute.return_value = lookup_res

    async def _incremental_stream(_prompt: str) -> AsyncIterator[str]:
        for tok in ["Employees ", "receive ", "15 ", "days ", "of ", "annual ", "leave."]:
            yield tok

    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        with (
            patch("app.api.v1.query.retriever_service.retrieve_hybrid", new_callable=AsyncMock, return_value=chunks),
            patch("app.api.v1.query.ollama_service.generate_stream", side_effect=_incremental_stream),
            patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/api/v1/query/stream", json={"query": "How much annual leave?"})
        assert resp.status_code == 200
        assert resp.text.count("event: token") >= 5
    finally:
        app.dependency_overrides.clear()

    async def _split_placeholder_stream(_prompt: str) -> AsyncIterator[str]:
        for tok in ["Contact ", "<PER", "SON_1>", "."]:
            yield tok

    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        with (
            patch("app.api.v1.query.retriever_service.retrieve_hybrid", new_callable=AsyncMock, return_value=chunks),
            patch("app.api.v1.query.ollama_service.generate_stream", side_effect=_split_placeholder_stream),
            patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/api/v1/query/stream", json={"query": "Who should I contact?"})
        assert resp.status_code == 200
        assert "<PERSON_1>" not in resp.text
        assert "event: refusal" in resp.text
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_streaming_cites_only_used_source_document(mock_user: User) -> None:
    doc_used = str(uuid.uuid4())
    doc_unused = str(uuid.uuid4())
    chunks = [
        RetrievedChunk(
            chunk_id="c-used",
            document_id=doc_used,
            chunk_index=0,
            text="USB storage devices are disabled on company laptops.",
            section="2. IT Security Requirements",
            score=0.92,
        ),
        RetrievedChunk(
            chunk_id="c-unused",
            document_id=doc_unused,
            chunk_index=0,
            text="Employees receive 25 days of paid annual leave.",
            section="Annual Leave",
            score=0.55,
        ),
    ]
    mock_db = AsyncMock()
    lookup_res = MagicMock()
    lookup_res.all.return_value = [
        (uuid.UUID(doc_used), "vaultrag_test_general.pdf"),
        (uuid.UUID(doc_unused), "employee_handbook.txt"),
    ]
    mock_db.execute.return_value = lookup_res

    async def _usb_stream(_prompt: str) -> AsyncIterator[str]:
        yield "USB storage devices are disabled on company laptops."

    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        with (
            patch("app.api.v1.query.retriever_service.retrieve_hybrid", new_callable=AsyncMock, return_value=chunks),
            patch("app.api.v1.query.ollama_service.generate_stream", side_effect=_usb_stream),
            patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/api/v1/query/stream", json={"query": "Can I use USB storage devices on my laptop?"})
        assert resp.status_code == 200
        assert "vaultrag_test_general.pdf" in resp.text
        assert "employee_handbook.txt" not in resp.text
    finally:
        app.dependency_overrides.clear()
