import logging
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.redaction_log import RedactionLog
from app.services.chunking import chunk_segments
from app.services.extractors import get_extractor
from app.services.redaction import DocumentRedactionContext, redaction_engine

logger = logging.getLogger(__name__)
UPLOAD_DIR = Path("uploads")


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
    stmt = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
    result = await db.execute(stmt)
    document = result.scalar_one_or_none()

    if document is None:
        raise ValueError(f"Document with ID '{document_id}' not found")

    # Step 1: Mark as processing
    document.status = "processing"
    document.error_message = None
    await db.commit()
    await db.refresh(document)

    file_path = upload_dir / document.filename

    try:
        if not file_path.exists():
            raise FileNotFoundError(f"File not found on disk at '{file_path}'")

        # Step 2: Extract text segments
        ext = Path(document.original_name).suffix.lower()
        extractor = get_extractor(ext)
        segments = extractor.extract(file_path)

        if not segments:
            raise ValueError(f"No extractable text found in '{document.original_name}'")

        # Step 3: Chunk text segments
        chunks = chunk_segments(
            segments=segments,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

        if not chunks:
            raise ValueError("Document produced 0 chunks after text extraction")

        # Step 4: Redact sensitive entities and build Chunk + RedactionLog records
        redaction_context = DocumentRedactionContext(document_id=document.id)
        db_chunks: list[Chunk] = []
        db_logs: list[RedactionLog] = []

        for c in chunks:
            chunk_id = uuid.uuid4()
            redacted_text, logs = redaction_engine.redact(
                text=c.text,
                context=redaction_context,
            )

            db_chunks.append(
                Chunk(
                    id=chunk_id,
                    document_id=document.id,
                    chunk_index=c.chunk_index,
                    text_redacted=redacted_text,
                    page_number=c.page_number,
                    section=c.section,
                    char_start=c.char_start,
                    char_end=c.char_end,
                    token_count=c.token_count,
                )
            )

            for entry in logs:
                db_logs.append(
                    RedactionLog(
                        document_id=document.id,
                        chunk_id=chunk_id,
                        entity_type=entry.entity_type,
                        placeholder=entry.placeholder,
                        confidence_score=entry.confidence_score,
                        start_char=entry.start_char,
                        end_char=entry.end_char,
                    )
                )

        db.add_all(db_chunks)
        if db_logs:
            db.add_all(db_logs)

        # Step 5: Mark document as indexed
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
        await db.rollback()

        # Update document record with failure state
        fail_stmt = select(Document).where(Document.id == document_id)
        fail_result = await db.execute(fail_stmt)
        fail_doc = fail_result.scalar_one_or_none()
        if fail_doc is not None:
            fail_doc.status = "failed"
            fail_doc.error_message = str(err)
            await db.commit()

        raise


async def run_ingestion_background(document_id: uuid.UUID) -> None:
    """Background task wrapper that executes ingestion within a dedicated database session."""
    async with AsyncSessionLocal() as session:
        try:
            await ingest_document(document_id=document_id, db=session)
        except Exception:
            logger.exception("Background ingestion failed for document %s", document_id)
