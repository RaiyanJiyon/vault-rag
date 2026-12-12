import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.permissions import get_allowed_departments
from app.models.user import User
from app.services.indexing.elasticsearch import ElasticsearchService
from app.services.indexing.qdrant import QdrantService
from app.services.rag.pipeline import RAGPipeline


def test_role_allowed_departments_mapping() -> None:
    admin = User(id=uuid.uuid4(), email="a@c.com", password_hash="h", role="admin", is_active=True)
    hr = User(id=uuid.uuid4(), email="hr@c.com", password_hash="h", role="hr_manager", is_active=True)
    user = User(id=uuid.uuid4(), email="u@c.com", password_hash="h", role="user", is_active=True)

    assert get_allowed_departments(admin) is None
    hr_depts = get_allowed_departments(hr)
    user_depts = get_allowed_departments(user)
    assert hr_depts is not None and "HR" in hr_depts
    assert user_depts is not None and "HR" not in user_depts
    assert "General" in user_depts


@pytest.mark.security
@pytest.mark.asyncio
async def test_qdrant_search_applies_department_filter() -> None:
    service = QdrantService(host="localhost", port=6333, collection_name="test_col")
    service._collection_ready = True
    service.client = AsyncMock()
    service.client.query_points.return_value = SimpleNamespace(points=[])

    await service.search([0.1] * 384, top_k=5, allowed_departments=["General", "Engineering"])
    filter_arg = service.client.query_points.call_args.kwargs["query_filter"]
    assert filter_arg is not None
    assert filter_arg.must[0].key == "department"
    assert filter_arg.must[0].match.any == ["General", "Engineering"]

    await service.search([0.1] * 384, top_k=5, allowed_departments=None)
    assert service.client.query_points.call_args.kwargs["query_filter"] is None


@pytest.mark.security
@pytest.mark.asyncio
async def test_elasticsearch_search_applies_department_filter() -> None:
    service = ElasticsearchService(url="http://localhost:9200", index_name="test_idx")
    service._index_ready = True
    service.client = AsyncMock()
    service.client.search.return_value = {"hits": {"hits": []}}

    await service.search("leave policy", top_k=5, allowed_departments=["HR", "General"])
    es_query = service.client.search.call_args.kwargs["query"]
    assert es_query["bool"]["filter"][0]["terms"]["department"] == ["HR", "General"]

    await service.search("leave policy", top_k=5, allowed_departments=None)
    assert service.client.search.call_args.kwargs["query"] == {
        "multi_match": {
            "query": "leave policy",
            "fields": ["text^2", "section^1.5"],
            "type": "best_fields",
        }
    }


@pytest.mark.security
@pytest.mark.asyncio
async def test_rag_pipeline_short_circuits_when_all_chunks_unauthorized_or_deleted() -> None:
    mock_retriever = AsyncMock()
    mock_retriever.retrieve_hybrid.return_value = [
        SimpleNamespace(
            chunk_id="c1",
            document_id=str(uuid.uuid4()),
            chunk_index=0,
            text="Secret HR doc",
            page_number=1,
            section=None,
            score=0.9,
        )
    ]
    mock_llm = AsyncMock()
    mock_db = AsyncMock()
    mock_result = MagicMock()
    # PostgreSQL authorized/non-deleted lookup returns empty -> unauthorized or deleted
    mock_result.all.return_value = []
    mock_db.execute.return_value = mock_result

    pipeline = RAGPipeline(retriever=mock_retriever, llm=mock_llm)
    res = await pipeline.execute(
        query="What is the leave policy?",
        db=mock_db,
        allowed_departments=["General"],
    )

    assert res.sources == []
    assert res.confidence_score == 0
    assert not mock_llm.generate.called
