import uuid
from collections.abc import AsyncIterator
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from elasticsearch import NotFoundError
from fastapi import HTTPException
from starlette.requests import Request

from app.core.rate_limit import RateLimiter
from app.services.audit import AuditAction, AuditEventData, record_audit_event
from app.services.indexing.elasticsearch import ElasticsearchService
from app.services.indexing.qdrant import QdrantService
from app.services.rag.confidence import calculate_confidence_score
from app.services.rag.llm import OllamaService
from app.services.rag.prompt import SYSTEM_PROMPT
from app.services.retrieval.retriever import RetrievedChunk


def _build_request(
    *,
    headers: dict[str, str] | None = None,
    client_host: str = "127.0.0.1",
    enforce_rate_limits: bool = False,
) -> Request:
    raw_headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or {}).items()]
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/query",
        "headers": raw_headers,
        "client": (client_host, 12345),
        "app": SimpleNamespace(state=SimpleNamespace(enforce_rate_limits=enforce_rate_limits)),
    }
    return Request(scope)


@pytest.mark.asyncio
async def test_audit_normalizes_ip_truncates_ua_and_flushes() -> None:
    mock_db = AsyncMock()
    mock_db.add = MagicMock()

    long_ua = "Agent/" + ("x" * 700)
    req = _build_request(headers={"x-forwarded-for": "203.0.113.9, 10.0.0.1", "user-agent": long_ua})
    event = await record_audit_event(
        db=mock_db,
        event_data=AuditEventData(action_type=AuditAction.USER_CREATED, actor_email="admin@vaultrag.io"),
        request=req,
    )

    assert event.ip_address == "203.0.113.9"
    assert event.user_agent is not None and len(event.user_agent) == 512
    mock_db.add.assert_called_once()
    mock_db.flush.assert_awaited_once()
    mock_db.commit.assert_not_awaited()

    bad_req = _build_request(headers={"x-forwarded-for": "not-an-ip-address"})
    bad_event = await record_audit_event(
        db=mock_db,
        event_data=AuditEventData(action_type=AuditAction.USER_LOGIN, success=False),
        request=bad_req,
    )
    assert bad_event.ip_address is None


@pytest.mark.asyncio
async def test_rate_limiter_enforces_limit_when_enabled() -> None:
    limiter = RateLimiter(max_requests=2, window_seconds=60, scope="test_scope")
    req = _build_request(headers={"x-forwarded-for": "198.51.100.4"}, enforce_rate_limits=True)

    await limiter(req)
    await limiter(req)
    with pytest.raises(HTTPException) as exc_info:
        await limiter(req)

    assert exc_info.value.status_code == 429
    assert exc_info.value.headers is not None
    assert int(exc_info.value.headers["Retry-After"]) >= 1

    # Different client IP still passes independently
    other_req = _build_request(headers={"x-forwarded-for": "198.51.100.5"}, enforce_rate_limits=True)
    await limiter(other_req)

    # Public (non-proxy) socket peer cannot spoof X-Forwarded-For to bypass rate limit
    public_spoof_1 = _build_request(client_host="203.0.113.77", headers={"x-forwarded-for": "1.1.1.1"}, enforce_rate_limits=True)
    public_spoof_2 = _build_request(client_host="203.0.113.77", headers={"x-forwarded-for": "2.2.2.2"}, enforce_rate_limits=True)
    public_spoof_3 = _build_request(client_host="203.0.113.77", headers={"x-forwarded-for": "3.3.3.3"}, enforce_rate_limits=True)
    await limiter(public_spoof_1)
    await limiter(public_spoof_2)
    with pytest.raises(HTTPException) as spoof_exc:
        await limiter(public_spoof_3)
    assert spoof_exc.value.status_code == 429

    limiter.reset()


@pytest.mark.asyncio
async def test_ollama_service_generate_and_stream_errors() -> None:
    service = OllamaService(base_url="http://ollama.local:11434/", model="llama3.2", timeout=5.0)
    mock_client = MagicMock()
    mock_client.is_closed = False

    ok_resp = MagicMock()
    ok_resp.raise_for_status = MagicMock()
    ok_resp.json.return_value = {"message": {"content": "  Policy grants 20 days.  "}}
    mock_client.post = AsyncMock(return_value=ok_resp)
    service._client = mock_client

    answer = await service.generate(f"{SYSTEM_PROMPT}\nUser Question: How many days?")
    assert answer == "Policy grants 20 days."
    sent_payload = mock_client.post.call_args.kwargs["json"]
    assert mock_client.post.call_args.args[0] == "http://ollama.local:11434/api/chat"
    assert sent_payload["messages"][0]["role"] == "system"
    assert sent_payload["messages"][1]["role"] == "user"

    # Simulate Ollama error inside stream chunk
    class _FakeStreamResponse:
        def raise_for_status(self) -> None:
            return None

        async def aiter_lines(self) -> AsyncIterator[str]:
            yield '{"message": {"content": "Part 1"}}'
            yield '{"error": "model overloaded"}'

        async def __aenter__(self) -> "_FakeStreamResponse":
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

    mock_client.stream = MagicMock(return_value=_FakeStreamResponse())
    tokens: list[str] = []
    with pytest.raises(RuntimeError, match="model overloaded"):
        async for tok in service.generate_stream("Hello"):
            tokens.append(tok)
    assert tokens == ["Part 1"]


@pytest.mark.asyncio
async def test_qdrant_and_elasticsearch_resilience_on_ensure_and_delete() -> None:
    qdrant = QdrantService(host="localhost", port=6333, collection_name="test_col", vector_dim=384)
    qdrant.client = MagicMock()
    qdrant.client.get_collections = AsyncMock(return_value=SimpleNamespace(collections=[]))
    qdrant.client.create_collection = AsyncMock()
    qdrant.client.create_payload_index = AsyncMock()

    await qdrant.ensure_collection_exists()
    await qdrant.ensure_collection_exists()  # Cached after first run
    qdrant.client.get_collections.assert_awaited_once()
    assert qdrant.client.create_payload_index.await_count == 2

    qdrant.client.delete = AsyncMock(side_effect=RuntimeError("Collection not found (404)"))
    await qdrant.delete_document_chunks(uuid.uuid4())  # Swallows 404 safely

    es = ElasticsearchService(url="http://localhost:9200", index_name="test_idx")
    es.client = MagicMock()
    es.client.indices = MagicMock()
    es.client.indices.exists = AsyncMock(return_value=False)
    es.client.indices.create = AsyncMock()
    await es.ensure_index_exists()
    await es.ensure_index_exists()
    es.client.indices.exists.assert_awaited_once()
    es.client.indices.create.assert_awaited_once()

    es.client.delete_by_query = AsyncMock(side_effect=NotFoundError("index_not_found", meta=MagicMock(), body=None))
    await es.delete_document_chunks(uuid.uuid4())


def test_confidence_score_exact_tokens_and_edge_cases() -> None:
    chunk = RetrievedChunk(
        chunk_id="c1",
        document_id="d1",
        chunk_index=0,
        text="Our engineering onboarding guide covers annual leave.",
        score=0.9,
    )
    # "car" must NOT substring-match "card" / "covers"; "annual" and "leave" match
    assert calculate_confidence_score("annual leave card", [chunk]) == 67
    # Query containing only stopwords yields 0, not 80
    assert calculate_confidence_score("is the and or", [chunk]) == 0
    # Empty chunks yields 0
    assert calculate_confidence_score("annual leave", []) == 0
