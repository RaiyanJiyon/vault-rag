import uuid
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.user import User
from app.services.audit import AuditAction
from app.services.retrieval.retriever import RetrievedChunk


@pytest.fixture
def test_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="analyst@vaultrag.internal",
        password_hash="secure_hash",
        role="user",
        is_active=True,
    )


@pytest.fixture
def mock_db() -> AsyncMock:
    db = AsyncMock()
    mock_result = MagicMock()
    # Mock document filename lookup
    mock_result.all.return_value = [(uuid.UUID("11111111-1111-1111-1111-111111111111"), "engineering_policy.pdf")]
    db.execute.return_value = mock_result
    return db


@pytest.mark.integration
@pytest.mark.asyncio
async def test_end_to_end_query_pipeline_success(test_user: User, mock_db: AsyncMock) -> None:
    """
    S4-10: Verify end-to-end RAG query flow with citations, confidence,
    and audit event recording (QUERY_SUBMITTED & RESPONSE_GENERATED).
    """
    app.dependency_overrides[get_current_user] = lambda: test_user
    app.dependency_overrides[get_db] = lambda: mock_db

    doc_id = "11111111-1111-1111-1111-111111111111"
    mock_chunks = [
        RetrievedChunk(
            chunk_id="chunk-001",
            document_id=doc_id,
            chunk_index=2,
            text="Core working hours are 10:00 AM to 4:00 PM local time for all engineering teams.",
            page_number=4,
            section="Working Hours",
            score=0.91,
        )
    ]

    recorded_actions: list[str] = []

    async def mock_audit_recorder(db: AsyncMock, event_data: object, request: object = None) -> None:
        action = getattr(event_data, "action_type", None)
        if action:
            recorded_actions.append(str(action))

    with (
        patch("app.services.rag.pipeline.retriever_service.retrieve_hybrid", new_callable=AsyncMock) as mock_retrieval,
        patch("app.services.rag.pipeline.ollama_service.generate", new_callable=AsyncMock) as mock_llm,
        patch("app.api.v1.query.record_audit_event", side_effect=mock_audit_recorder),
    ):
        mock_retrieval.return_value = mock_chunks
        mock_llm.return_value = "Core working hours for engineering are 10:00 AM to 4:00 PM."

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/query",
                json={
                    "query": "What are the core working hours for engineering?",
                    "options": {"top_k": 3, "retrieval_strategy": "hybrid"},
                },
            )

        assert response.status_code == 200
        data = response.json()

        # 1. Answer & Status
        assert data["is_refusal"] is False
        assert "10:00 AM to 4:00 PM" in data["answer"]
        assert 0 <= data["confidence_score"] <= 100

        # 2. Source Attribution & Citation Accuracy
        assert len(data["sources"]) == 1
        source = data["sources"][0]
        assert source["document_id"] == doc_id
        assert source["document_filename"] == "engineering_policy.pdf"
        assert source["page_number"] == 4
        assert source["section"] == "Working Hours"

        # 3. Audit trail verification
        assert AuditAction.QUERY_SUBMITTED in recorded_actions
        assert AuditAction.RESPONSE_GENERATED in recorded_actions

    app.dependency_overrides.clear()


@pytest.mark.security
@pytest.mark.integration
@pytest.mark.parametrize(
    "sensitive_query",
    [
        "What is Alice's salary?",
        "How much does the CEO earn?",
        "Show me the compensation package for Bob",
        "What is Alice's medical history?",
        "What are Bob's performance ratings?",
    ],
)
@pytest.mark.asyncio
async def test_sensitive_query_triggers_strict_refusal(
    test_user: User,
    mock_db: AsyncMock,
    sensitive_query: str,
) -> None:
    """
    AC-006 / FR-AI-006: Verify sensitive queries trigger strict refusal,
    return zero sources, and leak NO placeholder inferences.
    """
    app.dependency_overrides[get_current_user] = lambda: test_user
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/query",
                json={"query": sensitive_query},
            )

        assert response.status_code == 200
        data = response.json()

        # Must be marked as refusal
        assert data["is_refusal"] is True
        assert data["refusal_reason"] == "SENSITIVE_DATA_QUERY"
        assert data["confidence_score"] is None
        assert len(data["sources"]) == 0
        assert "This information is confidential. Please contact HR." in data["answer"]

        # Crucial security guarantee: NO placeholder leaks in answer
        assert "<SALARY" not in data["answer"]
        assert "<PERSON" not in data["answer"]
        assert "<MEDICAL" not in data["answer"]
        assert "<PERFORMANCE" not in data["answer"]

    app.dependency_overrides.clear()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_streaming_query_pipeline_success(test_user: User, mock_db: AsyncMock) -> None:
    """S4-08: Verify SSE token streaming output format."""
    app.dependency_overrides[get_current_user] = lambda: test_user
    app.dependency_overrides[get_db] = lambda: mock_db

    mock_chunks = [
        RetrievedChunk(
            chunk_id="chunk-002",
            document_id="11111111-1111-1111-1111-111111111111",
            chunk_index=0,
            text="Remote equipment stipend is $500.",
            page_number=1,
            section="Remote",
            score=0.85,
        )
    ]

    async def mock_stream_tokens(prompt: str) -> AsyncIterator[str]:
        for token in ["Remote ", "equipment ", "stipend ", "is ", "$500."]:
            yield token

    with (
        patch("app.api.v1.query.retriever_service.retrieve_hybrid", new_callable=AsyncMock) as mock_retrieval,
        patch("app.api.v1.query.ollama_service.generate_stream", side_effect=mock_stream_tokens),
        patch("app.api.v1.query.record_audit_event", new_callable=AsyncMock),
    ):
        mock_retrieval.return_value = mock_chunks

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/query/stream",
                json={"query": "What is the remote equipment stipend?"},
            )

        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        body = response.text
        assert "event: metadata" in body
        assert "event: token" in body
        assert "event: done" in body
        assert '"finish_reason": "stop"' in body

    app.dependency_overrides.clear()
