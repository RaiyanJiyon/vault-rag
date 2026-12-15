import asyncio
import logging
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.metrics import metrics
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.redaction_log import RedactionLog
from app.services.audit import AuditAction, AuditEventData, record_audit_event
from app.services.chunking import chunk_segments
from app.services.extractors import get_extractor
from app.services.extractors.base import ExtractedSegment
from app.services.indexing import elasticsearch_service, embedding_service, qdrant_service
from app.services.redaction import DocumentRedactionContext, RedactionLogEntry, redaction_engine

logger = logging.getLogger(__name__)
UPLOAD_DIR = settings.upload_dir


def _sanitize_ingestion_error(err: Exception) -> str:
    """Map raw exceptions to concise, path-free status messages for DB persistence."""
    if isinstance(err, FileNotFoundError):
        return "Uploaded source file missing during ingestion."
    if isinstance(err, ValueError):
        msg = str(err)
        if "Encrypted PDF" in msg or "exceeds maximum" in msg or "safety limit" in msg or "No extractable text" in msg:
            return msg
        return "Document content validation failed during ingestion."
    return "Document processing failed due to an internal error."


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


def _coalesce_segments(raw_segments: list[ExtractedSegment]) -> list[ExtractedSegment]:
    """Merge consecutive non-empty segments sharing the same (page_number, section) for cohesive chunking."""
    coalesced: list[ExtractedSegment] = []
    for seg in raw_segments:
        cleaned = seg.text.replace("\x00", "").strip()
        if not cleaned:
            continue
        if coalesced and coalesced[-1].page_number == seg.page_number and coalesced[-1].section == seg.section:
            coalesced[-1] = ExtractedSegment(
                text=f"{coalesced[-1].text}\n\n{cleaned}",
                page_number=seg.page_number,
                section=seg.section,
            )
        else:
            coalesced.append(
                ExtractedSegment(
                    text=cleaned,
                    page_number=seg.page_number,
                    section=seg.section,
                )
            )
    return coalesced


def _redact_segments(
    document_id: uuid.UUID,
    raw_segments: list[ExtractedSegment],
) -> tuple[list[ExtractedSegment], dict[int, list[RedactionLogEntry]]]:
    """Redact full segments and section headers before chunking."""
    context = DocumentRedactionContext(document_id=document_id)
    redacted_segments: list[ExtractedSegment] = []
    segment_logs: dict[int, list[RedactionLogEntry]] = {}

    for seg in _coalesce_segments(raw_segments):
        clean_text = seg.text

        redacted_text, logs = redaction_engine.redact(text=clean_text, context=context)

        redacted_section = seg.section
        if seg.section:
            clean_section = seg.section.replace("\x00", "").strip()
            if clean_section:
                redacted_section, section_logs = redaction_engine.redact(text=clean_section, context=context)
                for s_entry in section_logs:
                    s_entry.in_section = True
                logs.extend(section_logs)

        seg_idx = len(redacted_segments)
        segment_logs[seg_idx] = logs
        redacted_segments.append(
            ExtractedSegment(
                text=redacted_text,
                page_number=seg.page_number,
                section=redacted_section,
            )
        )

    return redacted_segments, segment_logs


def _map_redaction_logs(
    document_id: uuid.UUID,
    db_chunks: list[Chunk],
    chunks_by_segment: dict[int, list[Chunk]],
    segment_logs: dict[int, list[RedactionLogEntry]],
) -> list[RedactionLog]:
    """Map segment-level redaction entries to the chunk containing each placeholder."""
    db_logs: list[RedactionLog] = []
    for seg_idx, entries in segment_logs.items():
        seg_chunks = chunks_by_segment.get(seg_idx, [])
        fallback_chunk_id = seg_chunks[0].id if seg_chunks else (db_chunks[0].id if db_chunks else None)

        for entry in entries:
            matched_chunk_id = fallback_chunk_id
            if not entry.in_section:
                for ch in seg_chunks:
                    c_start = ch.char_start if ch.char_start is not None else 0
                    c_end = ch.char_end if ch.char_end is not None else 0
                    if c_start <= entry.redacted_start < c_end:
                        matched_chunk_id = ch.id
                        break

            db_logs.append(
                RedactionLog(
                    document_id=document_id,
                    chunk_id=matched_chunk_id,
                    entity_type=entry.entity_type,
                    placeholder=entry.placeholder,
                    confidence_score=entry.confidence_score,
                    start_char=None if entry.in_section else entry.start_char,
                    end_char=None if entry.in_section else entry.end_char,
                )
            )
    return db_logs


def _extract_redact_and_chunk(
    document: Document,
    file_path: Path,
    chunk_size: int,
    chunk_overlap: int,
) -> tuple[list[Chunk], list[RedactionLog]]:
    """
    Extract segments, redact PII on full segments AND section headers BEFORE chunking
    (preventing cross-boundary entity leakage), then split into chunks and map redaction logs.
    """
    if not file_path.exists():
        raise FileNotFoundError(f"File not found on disk at '{file_path}'")

    ext = Path(document.original_name).suffix.lower()
    raw_segments = get_extractor(ext).extract(file_path)
    if not raw_segments:
        raise ValueError(f"No extractable text found in '{document.original_name}'")

    redacted_segments, segment_logs = _redact_segments(document.id, raw_segments)
    if not redacted_segments:
        raise ValueError(f"No extractable text found in '{document.original_name}'")

    chunk_data_list = chunk_segments(
        segments=redacted_segments,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    if not chunk_data_list:
        raise ValueError("Document produced 0 chunks after text extraction")

    db_chunks: list[Chunk] = []
    chunks_by_segment: dict[int, list[Chunk]] = {}

    for c_data in chunk_data_list:
        chunk_model = Chunk(
            id=uuid.uuid4(),
            document_id=document.id,
            chunk_index=c_data.chunk_index,
            text_redacted=c_data.text,
            page_number=c_data.page_number,
            section=c_data.section,
            char_start=c_data.char_start,
            char_end=c_data.char_end,
            token_count=c_data.token_count,
        )
        db_chunks.append(chunk_model)
        chunks_by_segment.setdefault(c_data.segment_index, []).append(chunk_model)

    db_logs = _map_redaction_logs(document.id, db_chunks, chunks_by_segment, segment_logs)
    return db_chunks, db_logs


async def _index_chunks(chunks: list[Chunk], department: str) -> None:
    if not chunks:
        return
    texts = [chunk.text_redacted for chunk in chunks]
    vectors = await asyncio.to_thread(embedding_service.embed_texts, texts)
    await qdrant_service.upsert_chunks(chunks=chunks, vectors=vectors, department=department)
    await elasticsearch_service.index_chunks(chunks=chunks, department=department)
    for chunk in chunks:
        chunk.embedding_id = str(chunk.id)


async def _cleanup_external_indexes(document_id: uuid.UUID) -> None:
    try:
        await qdrant_service.delete_document_chunks(document_id)
    except Exception as err:
        logger.warning("Cleanup of Qdrant chunks failed for document %s: %s", document_id, err)
    try:
        await elasticsearch_service.delete_document_chunks(document_id)
    except Exception as err:
        logger.warning("Cleanup of Elasticsearch chunks failed for document %s: %s", document_id, err)


async def _mark_failed(document_id: uuid.UUID, error: Exception, db: AsyncSession) -> None:
    safe_message = _sanitize_ingestion_error(error)
    try:
        await db.rollback()
        stmt = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
        result = await db.execute(stmt)
        document = result.scalar_one_or_none()
        if document is not None:
            document.status = "failed"
            document.error_message = safe_message
            await record_audit_event(
                db=db,
                event_data=AuditEventData(
                    action_type=AuditAction.DOCUMENT_FAILED,
                    actor_id=document.uploader_id,
                    request_metadata={"document_id": str(document.id), "filename": document.original_name},
                    success=False,
                    error_detail=safe_message,
                ),
            )
            await db.commit()
    except Exception:
        async with AsyncSessionLocal() as fallback_db:
            stmt = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
            result = await fallback_db.execute(stmt)
            document = result.scalar_one_or_none()
            if document is not None:
                document.status = "failed"
                document.error_message = safe_message
                await record_audit_event(
                    db=fallback_db,
                    event_data=AuditEventData(
                        action_type=AuditAction.DOCUMENT_FAILED,
                        actor_id=document.uploader_id,
                        request_metadata={"document_id": str(document.id), "filename": document.original_name},
                        success=False,
                        error_detail=safe_message,
                    ),
                )
                await fallback_db.commit()


async def ingest_document(
    document_id: uuid.UUID,
    db: AsyncSession,
    upload_dir: Path = UPLOAD_DIR,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> Document:
    """
    Execute the document extraction, PII redaction (segment-level before chunking),
    chunking, embedding, and dual-index ingestion pipeline, purging raw uploads afterward.
    """
    document = await _get_document(document_id, db)

    # Step 1: Mark as processing
    await _mark_processing(document, db)

    file_path = upload_dir / document.filename
    raw_dept = (document.tags or {}).get("department")
    department = str(raw_dept) if isinstance(raw_dept, str) and raw_dept.strip() else "General"

    try:
        # Steps 2-4: Extract, redact full segments & headers, then chunk (offloaded from event loop)
        db_chunks, db_logs = await asyncio.to_thread(
            _extract_redact_and_chunk,
            document,
            file_path,
            chunk_size,
            chunk_overlap,
        )

        # Step 5: Generate embeddings and index redacted chunks in Qdrant & Elasticsearch
        await _index_chunks(db_chunks, department=department)

        # Guard against concurrent deletion during extraction/indexing
        fresh_doc_res = await db.execute(select(Document).where(Document.id == document_id))
        fresh_doc = fresh_doc_res.scalar_one_or_none()
        if fresh_doc is None or fresh_doc.deleted_at is not None:
            await _cleanup_external_indexes(document_id)
            raise ValueError(f"Document '{document_id}' was deleted during ingestion")

        db.add_all(db_chunks)
        if db_logs:
            db.add_all(db_logs)

        # Step 6: Mark document as indexed and purge unredacted raw upload from disk
        fresh_doc.status = "indexed"
        fresh_doc.chunk_count = len(db_chunks)
        fresh_doc.error_message = None

        await record_audit_event(
            db=db,
            event_data=AuditEventData(
                action_type=AuditAction.DOCUMENT_INDEXED,
                actor_id=fresh_doc.uploader_id,
                request_metadata={"document_id": str(fresh_doc.id), "filename": fresh_doc.original_name, "department": department},
                response_metadata={"chunk_count": len(db_chunks), "redaction_count": len(db_logs)},
                success=True,
            ),
        )

        await db.commit()
        await db.refresh(fresh_doc)
        file_path.unlink(missing_ok=True)
        metrics.documents_ingested_total.inc(status="indexed")
        for redaction in db_logs:
            metrics.pii_redactions_total.inc(entity_type=redaction.entity_type)
        logger.info(
            "Document %s successfully indexed with %d chunks and %d redactions (dept=%s)",
            document_id,
            len(db_chunks),
            len(db_logs),
            department,
        )
        return fresh_doc

    except Exception as err:
        metrics.documents_ingested_total.inc(status="failed")
        logger.exception("Ingestion failed for document %s: %s", document_id, err)
        await _cleanup_external_indexes(document_id)
        await _mark_failed(document_id, err, db)
        raise


async def run_ingestion_background(document_id: uuid.UUID) -> None:
    """Background task wrapper that executes ingestion within a dedicated database session."""
    async with AsyncSessionLocal() as session:
        try:
            await ingest_document(document_id=document_id, db=session)
        except Exception:
            logger.exception("Background ingestion failed for document %s", document_id)
