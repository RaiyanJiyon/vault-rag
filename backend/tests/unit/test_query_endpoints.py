import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.dependencies import get_current_user
from app.main import app
from app.models.user import User
from app.services.rag.pipeline import RAGResult, SourceCitation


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
