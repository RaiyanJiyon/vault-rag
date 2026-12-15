import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.chunk import Chunk
from app.models.document import Document
from app.models.redaction_log import RedactionLog
from app.services.ingestion import ingest_document
from app.services.redaction.engine import RedactionEngine
from app.services.redaction.placeholder import DocumentRedactionContext


def test_standard_entities_redaction() -> None:
    """Verify standard Presidio recognizers (Email, Phone) redact to standard placeholders."""
    engine = RedactionEngine()
    context = DocumentRedactionContext(document_id=uuid.uuid4())

    text = "Please reach out to support@vaultrag.com or call 555-019-2834."
    redacted_text, logs = engine.redact(text=text, context=context)

    assert "support@vaultrag.com" not in redacted_text
    assert "555-019-2834" not in redacted_text
    assert "<EMAIL_1>" in redacted_text
    assert "<PHONE_1>" in redacted_text
    assert len(logs) == 2


def test_custom_recognizers_redaction() -> None:
    """Verify custom recognizers: SALARY, CONTRACT_VALUE, PERFORMANCE_RATING, ACCOUNT_NUMBER."""
    engine = RedactionEngine()
    context = DocumentRedactionContext(document_id=uuid.uuid4())

    text = "Candidate base pay of $145,000 per year with fee of $2,500,000. Performance rating was exceeds expectations. Routing account number: 98765432101."
    redacted_text, logs = engine.redact(text=text, context=context)

    # Raw sensitive values must be absent
    assert "$145,000 per year" not in redacted_text
    assert "fee of $2,500,000" not in redacted_text
    assert "exceeds expectations" not in redacted_text
    assert "98765432101" not in redacted_text

    # Verify appropriate placeholder types generated
    entity_types = {log.entity_type for log in logs}
    assert "SALARY" in entity_types
    assert "CONTRACT_VALUE" in entity_types
    assert "PERFORMANCE_RATING" in entity_types
    assert "ACCOUNT_NUMBER" in entity_types


def test_policy_dates_and_durations_are_preserved_while_birth_dates_are_redacted() -> None:
    engine = RedactionEngine()
    context = DocumentRedactionContext(document_id=uuid.uuid4())
    text = (
        "Annual leave: employees receive 25 days of paid annual leave per calendar year. "
        "Up to five unused days may be carried over to the next year and must be used by 31 March. "
        "Eligible roles may work remotely up to three days per week. "
        "A home office allowance is provided once every three years. "
        "Bereavement leave: five days of paid leave. "
        "Jordan Lee, date of birth 1990-04-17. Review meeting scheduled for 12/05/2026."
    )

    redacted_text, logs = engine.redact(text=text, context=context)

    assert "25 days of paid annual leave" in redacted_text
    assert "five unused days" in redacted_text
    assert "31 March" in redacted_text
    assert "up to three days per week" in redacted_text
    assert "once every three years" in redacted_text
    assert "Bereavement leave: five days" in redacted_text
    assert "1990-04-17" not in redacted_text
    assert "12/05/2026" not in redacted_text
    assert "<DATE_1>" in redacted_text
    assert "<PERSON_1>" in redacted_text
    assert {entry.entity_type for entry in logs} == {
        "PERSON",
        "DATE_OF_BIRTH",
        "DATE_TIME",
    }


def test_placeholder_determinism_and_scoping() -> None:
    """Verify identical entities reuse the same placeholder, while distinct contexts reset."""
    engine = RedactionEngine()

    doc1_context = DocumentRedactionContext(document_id=uuid.uuid4())
    text1 = "Alice met with Bob. Later, Alice sent an email to Bob."
    redacted1, logs1 = engine.redact(text=text1, context=doc1_context)

    # In doc 1, Alice should consistently map to <PERSON_1>
    alice_logs = [log for log in logs1 if log.placeholder == "<PERSON_1>"]
    assert len(alice_logs) == 2
    assert "<PERSON_1>" in redacted1

    # In doc 2 (new context), a new employee should get <PERSON_1> (counter resets)
    doc2_context = DocumentRedactionContext(document_id=uuid.uuid4())
    text2 = "Charlie joined the security team today."
    redacted2, logs2 = engine.redact(text=text2, context=doc2_context)

    assert "<PERSON_1>" in redacted2
    assert logs2[0].placeholder == "<PERSON_1>"


def test_redaction_clean_and_empty_text() -> None:
    """Verify clean text without PII and empty text pass through without modifications."""
    engine = RedactionEngine()
    context = DocumentRedactionContext(document_id=uuid.uuid4())

    empty_redacted, empty_logs = engine.redact(text="   ", context=context)
    assert empty_redacted == "   "
    assert empty_logs == []

    clean_text = "Standard system architectural documentation for secure microservices."
    clean_redacted, clean_logs = engine.redact(text=clean_text, context=context)
    assert clean_redacted == clean_text
    assert clean_logs == []


@pytest.mark.security
@pytest.mark.asyncio
async def test_zero_pii_leakage_in_ingestion(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    S3-07 Security Verification:
    Ensure raw PII does not leak into database chunks, Qdrant vectors/payloads,
    or Elasticsearch BM25 index documents.
    """
    raw_sensitive_text = (
        "Confidential Review: Employee contact is robert.lang@corp-vault.io, "
        "mobile +1-555-432-1000. Annual salary of $175,000 per year. "
        "Final performance rating: exceeds expectations. Account number: 8877665544."
    )

    file_path = tmp_path / "sensitive_doc.txt"
    file_path.write_text(raw_sensitive_text, encoding="utf-8")

    doc = Document(
        id=uuid.uuid4(),
        filename="sensitive_doc.txt",
        original_name="sensitive_doc.txt",
        file_size=len(raw_sensitive_text.encode("utf-8")),
        mime_type="text/plain",
        uploader_id=uuid.uuid4(),
        status="pending",
    )

    persisted_entities: list[object] = []
    mock_db = AsyncMock()

    def capture_add_all(items: list[object]) -> None:
        persisted_entities.extend(items)

    mock_db.add = MagicMock()
    mock_db.add_all = MagicMock(side_effect=capture_add_all)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = doc
    mock_db.execute.return_value = mock_result

    # Intercept calls to Qdrant and Elasticsearch
    qdrant_spy = AsyncMock()
    es_spy = AsyncMock()
    monkeypatch.setattr("app.services.ingestion.qdrant_service.upsert_chunks", qdrant_spy)
    monkeypatch.setattr("app.services.ingestion.elasticsearch_service.index_chunks", es_spy)
    monkeypatch.setattr(
        "app.services.ingestion.embedding_service.embed_texts",
        lambda texts: [[0.05] * 384 for _ in texts],
    )

    result_doc = await ingest_document(
        document_id=doc.id,
        db=mock_db,
        upload_dir=tmp_path,
    )

    assert result_doc.status == "indexed"

    # 1. Verify DB Chunks contain ZERO raw PII
    db_chunks = [e for e in persisted_entities if isinstance(e, Chunk)]
    assert len(db_chunks) > 0
    raw_leaks = [
        "robert.lang@corp-vault.io",
        "+1-555-432-1000",
        "$175,000",
        "exceeds expectations",
        "8877665544",
    ]
    for chunk in db_chunks:
        for leak in raw_leaks:
            assert leak not in chunk.text_redacted

    # 2. Verify Redaction Logs were recorded in DB
    db_logs = [e for e in persisted_entities if isinstance(e, RedactionLog)]
    assert len(db_logs) >= 4

    # 3. Verify Qdrant payload contains ZERO raw PII
    assert qdrant_spy.called
    qdrant_kwargs = qdrant_spy.call_args.kwargs
    indexed_chunks: list[Chunk] = qdrant_kwargs["chunks"]
    for chunk in indexed_chunks:
        for leak in raw_leaks:
            assert leak not in chunk.text_redacted

    # 4. Verify Elasticsearch chunks contain ZERO raw PII
    assert es_spy.called
    es_kwargs = es_spy.call_args.kwargs
    es_chunks: list[Chunk] = es_kwargs["chunks"]
    for chunk in es_chunks:
        for leak in raw_leaks:
            assert leak not in chunk.text_redacted


def test_shorthand_salary_disciplinary_and_id_recognizers() -> None:
    engine = RedactionEngine()
    ctx = DocumentRedactionContext(document_id=uuid.uuid4())
    text = "Candidate earns $85k annually. Employee received a written warning for attendance. Passport No: AB1234567 and Driver's License #: DL998877."
    redacted, logs = engine.redact(text=text, context=ctx)
    assert "$85k" not in redacted
    assert "written warning" not in redacted
    assert "AB1234567" not in redacted
    assert "DL998877" not in redacted
    entity_types = {entry.entity_type for entry in logs}
    assert {"SALARY", "DISCIPLINARY_RECORD", "US_PASSPORT", "US_DRIVER_LICENSE"}.issubset(entity_types)


def test_preserves_non_pii_budgets_effective_dates_and_office_locations() -> None:
    engine = RedactionEngine()
    ctx = DocumentRedactionContext(document_id=uuid.uuid4())
    text = (
        "The remote work equipment budget is $1,500 per employee. "
        "This policy takes effect on January 15, 2026 for all London office staff."
    )
    redacted, _ = engine.redact(text=text, context=ctx)
    assert "$1,500" in redacted
    assert "January 15, 2026" in redacted
    assert "London office" in redacted
