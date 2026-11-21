import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.document import Document
from app.services.ingestion import ingest_document


@pytest.mark.asyncio
async def test_ingest_document_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    file_path = tmp_path / "doc_1.txt"
    file_path.write_text("VaultRAG secure document text ingestion test content.", encoding="utf-8")

    doc = Document(
        id=uuid.uuid4(),
        filename="doc_1.txt",
        original_name="sample.txt",
        file_size=54,
        mime_type="text/plain",
        uploader_id=uuid.uuid4(),
        status="pending",
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.add_all = MagicMock()

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = doc
    mock_db.execute.return_value = mock_result

    monkeypatch.setattr("app.services.ingestion.qdrant_service.upsert_chunks", AsyncMock())
    monkeypatch.setattr("app.services.ingestion.elasticsearch_service.index_chunks", AsyncMock())
    monkeypatch.setattr("app.services.ingestion.embedding_service.embed_texts", lambda texts: [[0.1] * 384 for _ in texts])

    result_doc = await ingest_document(
        document_id=doc.id,
        db=mock_db,
        upload_dir=tmp_path,
    )

    assert result_doc.status == "indexed"
    assert result_doc.chunk_count == 1
    assert result_doc.error_message is None
    assert mock_db.add_all.called


@pytest.mark.asyncio
async def test_ingest_document_missing_file_fails(tmp_path: Path) -> None:
    doc = Document(
        id=uuid.uuid4(),
        filename="non_existent.txt",
        original_name="non_existent.txt",
        file_size=100,
        mime_type="text/plain",
        uploader_id=uuid.uuid4(),
        status="pending",
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.add_all = MagicMock()

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = doc
    mock_db.execute.return_value = mock_result

    with pytest.raises(FileNotFoundError):
        await ingest_document(
            document_id=doc.id,
            db=mock_db,
            upload_dir=tmp_path,
        )

    assert doc.status == "failed"
    assert doc.error_message is not None
