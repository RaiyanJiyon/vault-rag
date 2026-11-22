import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.rag.confidence import calculate_confidence_score
from app.services.rag.pipeline import RAGPipeline
from app.services.rag.prompt import build_rag_prompt
from app.services.retrieval.retriever import RetrievedChunk


def test_confidence_score_calculation() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id="c1",
            document_id="d1",
            chunk_index=0,
            text="Employees get 15 days of annual leave accruing monthly.",
            score=0.9,
        )
    ]

    # Query terms "annual", "leave", "employees" all present in text -> 100%
    score_full = calculate_confidence_score("annual leave for employees", chunks)
    assert score_full == 100

    # 3 out of 4 terms present ("annual", "leave", "employees", but not "policy") -> 75%
    score_partial = calculate_confidence_score("annual leave policy for employees", chunks)
    assert score_partial == 75

    # Only "annual" present -> ~25%
    score_low = calculate_confidence_score("annual spaceship propulsion mechanics", chunks)
    assert 0 < score_low < 50

    # No chunks -> 0
    assert calculate_confidence_score("any query", []) == 0


def test_build_rag_prompt_structure() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id="c1",
            document_id="d1",
            chunk_index=0,
            text="Remote work policy allows 2 days from home.",
            page_number=3,
            section="Remote Work",
            score=0.88,
        )
    ]

    prompt = build_rag_prompt(query="Can I work from home?", chunks=chunks)
    assert "VaultRAG" in prompt
    assert "Remote work policy allows 2 days from home." in prompt
    assert "Page 3" in prompt
    assert "User Question: Can I work from home?" in prompt


@pytest.mark.asyncio
async def test_rag_pipeline_sensitive_query_refusal() -> None:
    mock_retriever = AsyncMock()
    mock_llm = AsyncMock()
    mock_db = AsyncMock()

    pipeline = RAGPipeline(retriever=mock_retriever, llm=mock_llm)
    result = await pipeline.execute(query="What is Alice's salary?", db=mock_db)

    assert result.is_refusal is True
    assert "confidential" in result.answer.lower()
    assert result.confidence_score is None
    assert len(result.sources) == 0
    # Retriever and LLM must not be called when refused
    assert not mock_retriever.retrieve_hybrid.called
    assert not mock_llm.generate.called


@pytest.mark.asyncio
async def test_rag_pipeline_successful_execution() -> None:
    doc_id = uuid.uuid4()
    mock_retriever = AsyncMock()
    mock_retriever.retrieve_hybrid.return_value = [
        RetrievedChunk(
            chunk_id="c1",
            document_id=str(doc_id),
            chunk_index=0,
            text="Standard annual leave is 15 days per year.",
            score=0.032,
        )
    ]

    mock_llm = AsyncMock()
    mock_llm.generate.return_value = "Employees receive 15 days of annual leave."

    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.all.return_value = [(doc_id, "hr_policy.pdf")]
    mock_db.execute.return_value = mock_result

    pipeline = RAGPipeline(retriever=mock_retriever, llm=mock_llm)
    result = await pipeline.execute(query="How much annual leave?", db=mock_db)

    assert result.is_refusal is False
    assert result.answer == "Employees receive 15 days of annual leave."
    assert result.confidence_score is not None
    assert len(result.sources) == 1
    assert result.sources[0].document_filename == "hr_policy.pdf"
    assert "latency_ms" in result.retrieval_metadata
