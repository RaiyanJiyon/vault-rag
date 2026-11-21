import logging
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.redaction_log import RedactionLog
from app.services.chunking import ChunkData, chunk_segments
from app.services.extractors import get_extractor
from app.services.indexing import elasticsearch_service, embedding_service, qdrant_service
from app.services.redaction import DocumentRedactionContext, redaction_engine

logger = logging.getLogger(__name__)
UPLOAD_DIR = Path("uploads")


async def _get_document(document_id: uuid.UUID, db: AsyncSession) -> Document:
    stmt = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
    result = await db.execute(stmt)
    document = result.scalar_one_or_none()
    if document is None:
        raise ValueError(f"Document with ID '{document_id}' not found")
    return document


async def _mark_processing(document: Document, db: AsyncSession) -> None:
    document.status = "processing"
    document.error_message = None
    await db.commit()
    await db.refresh(document)


def _extract_chunks(
    document: Document,
    file_path: Path,
    chunk_size: int,
    chunk_overlap: int,
) -> list[ChunkData]:
    if not file_path.exists():
        raise FileNotFoundError(f"File not found on disk at '{file_path}'")

    ext = Path(document.original_name).suffix.lower()
    segments = get_extractor(ext).extract(file_path)
    if not segments:
        raise ValueError(f"No extractable text found in '{document.original_name}'")

    chunks = chunk_segments(
        segments=segments,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    if not chunks:
        raise ValueError("Document produced 0 chunks after text extraction")
    return chunks


def _redact_chunks(
    document_id: uuid.UUID,
    chunks: list[ChunkData],
) -> tuple[list[Chunk], list[RedactionLog]]:
    context = DocumentRedactionContext(document_id=document_id)
    db_chunks: list[Chunk] = []
    db_logs: list[RedactionLog] = []

    for chunk in chunks:
        chunk_id = uuid.uuid4()
        redacted_text, logs = redaction_engine.redact(text=chunk.text, context=context)
        db_chunks.append(
            Chunk(
                id=chunk_id,
                document_id=document_id,
                chunk_index=chunk.chunk_index,
                text_redacted=redacted_text,
                page_number=chunk.page_number,
                section=chunk.section,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                token_count=chunk.token_count,
            )
        )
        db_logs.extend(
            RedactionLog(
                document_id=document_id,
                chunk_id=chunk_id,
                entity_type=entry.entity_type,
                placeholder=entry.placeholder,
                confidence_score=entry.confidence_score,
                start_char=entry.start_char,
                end_char=entry.end_char,
            )
            for entry in logs
        )

    return db_chunks, db_logs


async def _index_chunks(chunks: list[Chunk]) -> None:
    if not chunks:
        return
    texts = [chunk.text_redacted for chunk in chunks]
    vectors = embedding_service.embed_texts(texts)
    await qdrant_service.upsert_chunks(chunks=chunks, vectors=vectors)
    await elasticsearch_service.index_chunks(chunks=chunks)
    for chunk in chunks:
        chunk.embedding_id = str(chunk.id)


async def _mark_failed(document_id: uuid.UUID, error: Exception, db: AsyncSession) -> None:
    await db.rollback()
    stmt = select(Document).where(Document.id == document_id)
    result = await db.execute(stmt)
    document = result.scalar_one_or_none()
    if document is not None:
        document.status = "failed"
        document.error_message = str(error)
        await db.commit()


async def ingest_document(
    document_id: uuid.UUID,
    db: AsyncSession,
    upload_dir: Path = UPLOAD_DIR,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> Document:
    """
    Execute the document extraction and chunking ingestion pipeline.

    1. Transition document status to 'processing'.
    2. Extract text segments based on file type.
    3. Generate chunks preserving page/section metadata.
    4. Persist chunks to the PostgreSQL 'chunks' table.
    5. Update document status to 'indexed' with chunk_count.
    """
    document = await _get_document(document_id, db)

    # Step 1: Mark as processing
    await _mark_processing(document, db)

    file_path = upload_dir / document.filename

    try:
        # Steps 2–3: Extract and chunk text, then redact chunks.
        chunks = _extract_chunks(document, file_path, chunk_size, chunk_overlap)
        db_chunks, db_logs = _redact_chunks(document.id, chunks)

        # Step 5: Generate embeddings and index redacted chunks in Qdrant
        await _index_chunks(db_chunks)

        db.add_all(db_chunks)
        if db_logs:
            db.add_all(db_logs)

        # Step 6: Mark document as indexed
        document.status = "indexed"
        document.chunk_count = len(chunks)
        document.error_message = None

        await db.commit()
        await db.refresh(document)
        logger.info(
            "Document %s successfully indexed with %d chunks and %d redactions",
            document_id,
            len(chunks),
            len(db_logs),
        )
        return document

    except Exception as err:
        logger.exception("Ingestion failed for document %s: %s", document_id, err)
        await _mark_failed(document_id, err, db)
        raise


async def run_ingestion_background(document_id: uuid.UUID) -> None:
    """Background task wrapper that executes ingestion within a dedicated database session."""
    async with AsyncSessionLocal() as session:
        try:
            await ingest_document(document_id=document_id, db=session)
        except Exception:
            logger.exception("Background ingestion failed for document %s", document_id)
