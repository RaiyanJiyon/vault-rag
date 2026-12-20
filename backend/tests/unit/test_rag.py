import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.rag.answer_validation import find_unsupported_quantities, select_used_chunks, strip_inline_source_references
from app.services.rag.confidence import calculate_confidence_score
from app.services.rag.pipeline import RAGPipeline, build_retrieval_query
from app.services.rag.prompt import SYSTEM_PROMPT, build_rag_prompt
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


def test_prompt_preserves_source_quantities_and_hides_internal_source_labels() -> None:
    assert "Preserve every number, date, duration, and unit exactly as stated" in SYSTEM_PROMPT
    assert "three years is not three months" in SYSTEM_PROMPT
    assert "Never repeat them or guess the hidden value" in SYSTEM_PROMPT
    assert "Do not include internal source labels such as `Source [1]`" in SYSTEM_PROMPT


def test_quantity_validation_catches_wrong_value_and_cross_fact_unit() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id="remote",
            document_id="d1",
            chunk_index=0,
            text=("Eligible roles may work remotely up to three days per week. A home office allowance of 400 USD is provided once every three years."),
            score=0.9,
        ),
        RetrievedChunk(
            chunk_id="pension",
            document_id="d2",
            chunk_index=1,
            text="Employees become eligible for pension matching after completing three months of service.",
            score=0.7,
        ),
    ]

    wrong_number = "Eligible roles may work remotely up to three days per week. A home office allowance of 400 USD is provided once every 32 days."
    wrong_fact_unit = "A home office allowance of 400 USD is provided once every three months."

    assert find_unsupported_quantities(wrong_number, chunks) == ["32 days"]
    assert find_unsupported_quantities(wrong_fact_unit, chunks) == ["three months"]


def test_quantity_validation_accepts_supported_quantities_and_rejects_placeholders() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id="remote",
            document_id="d1",
            chunk_index=0,
            text=("Eligible roles may work remotely up to three days per week. A home office allowance of 400 USD is provided once every three years."),
            score=0.9,
        )
    ]

    supported = "Eligible roles may work remotely up to 3 days per week. A home office allowance of $400 is provided once every 3 years."

    assert find_unsupported_quantities(supported, chunks) == []
    assert find_unsupported_quantities("The limit is <DATE_2>.", chunks) == ["redaction placeholder"]


@pytest.mark.asyncio
async def test_pipeline_retries_unsupported_quantity_and_removes_inline_sources() -> None:
    doc_id = uuid.uuid4()
    chunks = [
        RetrievedChunk(
            chunk_id="remote",
            document_id=str(doc_id),
            chunk_index=0,
            text=("Eligible roles may work remotely up to three days per week. A home office allowance of 400 USD is provided once every three years."),
            score=0.9,
        ),
        RetrievedChunk(
            chunk_id="pension",
            document_id=str(doc_id),
            chunk_index=1,
            text="Employees become eligible for pension matching after completing three months of service.",
            score=0.7,
        ),
    ]
    mock_retriever = AsyncMock()
    mock_retriever.retrieve_hybrid.return_value = chunks
    mock_llm = AsyncMock()
    mock_llm.generate.side_effect = [
        "A home office allowance of 400 USD is provided once every three months.",
        "A home office allowance of 400 USD is provided once every three years. Supported by Source [1].",
    ]
    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.all.return_value = [(doc_id, "employee_handbook.txt")]
    mock_db.execute.return_value = mock_result

    result = await RAGPipeline(retriever=mock_retriever, llm=mock_llm).execute(
        query="How often is the home office allowance provided?",
        db=mock_db,
    )

    assert mock_llm.generate.await_count == 2
    assert "three years" in result.answer
    assert "three months" not in result.answer
    assert "Source [1]" not in result.answer


@pytest.mark.asyncio
async def test_pipeline_falls_back_when_retry_still_has_unsupported_quantity() -> None:
    doc_id = uuid.uuid4()
    chunk = RetrievedChunk(
        chunk_id="remote",
        document_id=str(doc_id),
        chunk_index=0,
        text="A home office allowance of 400 USD is provided once every three years.",
        score=0.9,
    )
    mock_retriever = AsyncMock()
    mock_retriever.retrieve_hybrid.return_value = [chunk]
    mock_llm = AsyncMock()
    mock_llm.generate.side_effect = [
        "The allowance is provided every 32 days.",
        "The allowance is provided every 32 days.",
    ]
    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.all.return_value = [(doc_id, "employee_handbook.txt")]
    mock_db.execute.return_value = mock_result

    result = await RAGPipeline(retriever=mock_retriever, llm=mock_llm).execute(
        query="How often is the home office allowance provided?",
        db=mock_db,
    )

    assert result.answer == "I cannot find sufficient information in the available documents to answer this question."
    assert mock_llm.generate.await_count == 2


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


def test_answer_validation_handles_crlf_sentence_offsets_and_inline_citations() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id="c1",
            document_id="d1",
            chunk_index=0,
            text="Employees receive 15 days of annual leave.\r\n\r\nContractors receive 5 days of sick leave.",
            score=0.9,
        )
    ]
    answer = "Employees receive 15 days of annual leave (Source [1]).\r\n\r\nContractors receive 5 days of sick leave."
    cleaned = strip_inline_source_references(answer)
    assert cleaned == "Employees receive 15 days of annual leave.\nContractors receive 5 days of sick leave."
    assert find_unsupported_quantities(answer, chunks) == []


def test_quantity_validation_accepts_bullets_and_paraphrases() -> None:
    bullet_chunk = RetrievedChunk(chunk_id="b1", document_id="d1", chunk_index=0, text="Annual Leave:\n- 15 days", score=0.9)
    assert find_unsupported_quantities("Employees receive 15 days of annual leave.", [bullet_chunk]) == []

    paraphrase_chunk = RetrievedChunk(
        chunk_id="p1",
        document_id="d1",
        chunk_index=0,
        text="Full-time staff receive 25 days of paid vacation annually.",
        score=0.9,
    )
    assert find_unsupported_quantities("You get 25 days off per year.", [paraphrase_chunk]) == []


def test_followup_retrieval_query_and_plural_confidence() -> None:
    history = [("user", "What is the parental leave policy?"), ("assistant", "Full-time employees get 16 weeks.")]
    assert build_retrieval_query("What about contractors?", history) == "What is the parental leave policy? What about contractors?"

    prompt = build_rag_prompt("What about contractors?", [], history=history)
    assert "Conversation History:" in prompt
    assert "Previous User: What is the parental leave policy?" in prompt

    chunk = RetrievedChunk(chunk_id="c1", document_id="d1", chunk_index=0, text="Our company policy covers working hours.", score=0.9)
    assert calculate_confidence_score("company policies work", [chunk]) == 100


def test_select_used_chunks_excludes_unused_candidate_documents() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id="c_general",
            document_id="doc-general",
            chunk_index=0,
            text="Passwords must be at least 14 characters long and MFA is mandatory.",
            section="2. IT Security Requirements",
            score=0.9,
        ),
        RetrievedChunk(
            chunk_id="c_handbook",
            document_id="doc-handbook",
            chunk_index=0,
            text="Employees receive 25 days of paid annual leave per calendar year.",
            section="Annual Leave",
            score=0.6,
        ),
        RetrievedChunk(
            chunk_id="c_small",
            document_id="doc-small",
            chunk_index=0,
            text="Welcome to the company onboarding portal.",
            section="Introduction",
            score=0.5,
        ),
    ]
    used = select_used_chunks("Passwords must be at least 14 characters long.", chunks)
    assert [c.document_id for c in used] == ["doc-general"]
    assert select_used_chunks("I cannot find sufficient information in the available documents to answer this question.", chunks) == []


def test_strip_inline_source_references_cleans_excerpt_labels_and_pipe_artifacts() -> None:
    raw = "According to | Page 1, Section 2. IT Security Requirements, passwords must be at least 14 characters long. (Excerpt 1)"
    cleaned = strip_inline_source_references(raw)
    assert cleaned == "According to Page 1, Section 2. IT Security Requirements, passwords must be at least 14 characters long."


def test_markdown_formatted_answer_preserves_grounding_and_source_attribution() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id="c_sec",
            document_id="doc-sec",
            chunk_index=0,
            text="Passwords must be at least 14 characters long. MFA is mandatory. Employees get 15 days of annual leave.",
            section="IT Security",
            score=0.9,
        )
    ]
    md_answer = "- Passwords: at least **14 characters**\n- Annual leave: **15 days**"
    assert find_unsupported_quantities(md_answer, chunks) == []
    assert [c.document_id for c in select_used_chunks(md_answer, chunks)] == ["doc-sec"]
