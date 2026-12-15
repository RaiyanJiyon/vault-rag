from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.retrieval.retriever import RetrieverService


@pytest.fixture
def mock_dependencies() -> tuple[MagicMock, AsyncMock, AsyncMock]:
    mock_embedder = MagicMock()
    mock_embedder.embed_texts.return_value = [[0.1] * 384]

    mock_qdrant = AsyncMock()
    mock_es = AsyncMock()
    return mock_embedder, mock_qdrant, mock_es


@pytest.mark.asyncio
async def test_semantic_search(mock_dependencies: tuple[MagicMock, AsyncMock, AsyncMock]) -> None:
    embedder, qdrant, es = mock_dependencies
    qdrant.search.return_value = [
        {
            "chunk_id": "c1",
            "document_id": "d1",
            "chunk_index": 0,
            "text": "Annual leave policy",
            "page_number": 1,
            "section": "Leave",
            "score": 0.92,
        }
    ]

    retriever = RetrieverService(qdrant=qdrant, es=es, embedder=embedder)
    results = await retriever.retrieve_semantic("leave policy", top_k=1)

    assert len(results) == 1
    assert results[0].chunk_id == "c1"
    assert results[0].score == 0.92
    assert qdrant.search.called


@pytest.mark.asyncio
async def test_keyword_search(mock_dependencies: tuple[MagicMock, AsyncMock, AsyncMock]) -> None:
    embedder, qdrant, es = mock_dependencies
    es.search.return_value = [
        {
            "chunk_id": "c2",
            "document_id": "d2",
            "chunk_index": 1,
            "text": "Health benefits guide",
            "page_number": 2,
            "section": "Benefits",
            "score": 4.5,
        }
    ]

    retriever = RetrieverService(qdrant=qdrant, es=es, embedder=embedder)
    results = await retriever.retrieve_keyword("health benefits", top_k=1)

    assert len(results) == 1
    assert results[0].chunk_id == "c2"
    assert results[0].score == 4.5
    assert es.search.called


@pytest.mark.asyncio
async def test_hybrid_rrf_scoring(mock_dependencies: tuple[MagicMock, AsyncMock, AsyncMock]) -> None:
    embedder, qdrant, es = mock_dependencies

    # c1 is rank 1 in semantic, rank 2 in keyword
    # c2 is rank 2 in semantic, rank 1 in keyword
    # c3 is only in semantic at rank 3
    qdrant.search.return_value = [
        {"chunk_id": "c1", "document_id": "d1", "chunk_index": 0, "text": "Doc 1", "score": 0.95},
        {"chunk_id": "c2", "document_id": "d2", "chunk_index": 0, "text": "Doc 2", "score": 0.85},
        {"chunk_id": "c3", "document_id": "d3", "chunk_index": 0, "text": "Doc 3", "score": 0.70},
    ]
    es.search.return_value = [
        {"chunk_id": "c2", "document_id": "d2", "chunk_index": 0, "text": "Doc 2", "score": 8.0},
        {"chunk_id": "c1", "document_id": "d1", "chunk_index": 0, "text": "Doc 1", "score": 7.0},
    ]

    retriever = RetrieverService(qdrant=qdrant, es=es, embedder=embedder)
    results = await retriever.retrieve_hybrid("test query", top_k=3, rrf_k=60)

    assert len(results) == 2
    # c1 and c2 appear in both and have identical ranks (1+2 and 2+1)
    # c1 score: 1/(60+1) + 1/(60+2) = 1/61 + 1/62 = 0.01639 + 0.01613 = 0.03252
    # c3 is only in one: 1/(60+3) = 1/63 = 0.01587, so it falls below
    # the 60% relative relevance cutoff and is not returned as a citation.
    top_ids = {results[0].chunk_id, results[1].chunk_id}
    assert top_ids == {"c1", "c2"}


@pytest.mark.asyncio
async def test_hybrid_retains_rank_one_single_source_match_and_degrades_on_backend_failure(
    mock_dependencies: tuple[MagicMock, AsyncMock, AsyncMock],
) -> None:
    embedder, qdrant, es = mock_dependencies
    qdrant.search.return_value = [
        {"chunk_id": "c_overlap", "document_id": "d1", "chunk_index": 0, "text": "Overlap", "score": 0.95},
        {"chunk_id": "c_sem_only", "document_id": "d2", "chunk_index": 0, "text": "Semantic", "score": 0.90},
    ]
    es.search.return_value = [
        {"chunk_id": "c_overlap", "document_id": "d1", "chunk_index": 0, "text": "Overlap", "score": 8.0},
    ]
    # Note: c_sem_only is rank 2 in semantic (1/62 = 0.01613) while c_overlap is 2/61 = 0.03279.
    # If c_sem_only is rank 1 in semantic (1/61 = 0.01639), it meets 0.50 * 0.03279 = 0.01639.
    qdrant.search.return_value = [
        {"chunk_id": "c_sem_only", "document_id": "d2", "chunk_index": 0, "text": "Semantic", "score": 0.96},
        {"chunk_id": "c_overlap", "document_id": "d1", "chunk_index": 0, "text": "Overlap", "score": 0.95},
    ]
    retriever = RetrieverService(qdrant=qdrant, es=es, embedder=embedder)
    results = await retriever.retrieve_hybrid("test query", top_k=3, rrf_k=60)
    assert [r.chunk_id for r in results] == ["c_overlap", "c_sem_only"]

    with pytest.raises(ValueError, match="positive"):
        await retriever.retrieve_hybrid("q", top_k=0)

    qdrant.search.side_effect = RuntimeError("qdrant down")
    es.search.return_value = [{"chunk_id": "c_kw", "document_id": "d3", "chunk_index": 0, "text": "Keyword fallback", "score": 5.0}]
    fallback_results = await retriever.retrieve_hybrid("q", top_k=2)
    assert [r.chunk_id for r in fallback_results] == ["c_kw"]

    es.search.side_effect = RuntimeError("es down")
    with pytest.raises(RuntimeError, match="qdrant down"):
        await retriever.retrieve_hybrid("q", top_k=2)


@pytest.mark.asyncio
async def test_rerank_chunks_rescores_with_semantic_and_section_signals(
    mock_dependencies: tuple[MagicMock, AsyncMock, AsyncMock],
) -> None:
    from app.services.retrieval.retriever import RetrievedChunk

    embedder, qdrant, es = mock_dependencies
    # Query vector [1, 0], chunk 0 [0.4, 0.9], chunk 1 [0.95, 0.1]
    embedder.embed_texts.return_value = [[1.0, 0.0], [0.4, 0.9], [0.95, 0.1]]
    retriever = RetrieverService(qdrant=qdrant, es=es, embedder=embedder)

    candidates = [
        RetrievedChunk(chunk_id="c1", document_id="d1", chunk_index=0, text="General rules.", section="General", score=0.9),
        RetrievedChunk(chunk_id="c2", document_id="d2", chunk_index=0, text="Annual leave is 25 days.", section="Annual Leave", score=0.5),
    ]
    reranked = await retriever.rerank_chunks("annual leave", candidates, top_k=1)
    assert len(reranked) == 1
    assert reranked[0].chunk_id == "c2"
