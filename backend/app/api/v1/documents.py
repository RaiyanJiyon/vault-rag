import asyncio
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import CurrentUser
from app.core.permissions import AdminUser, UserRole, get_allowed_departments
from app.core.rate_limit import upload_rate_limiter
from app.models.chunk import Chunk
from app.models.document import Document
from app.schemas.document import (
    DocumentChunkItem,
    DocumentChunksResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentUploadResponse,
)
from app.services.audit import AuditAction, AuditEventData, record_audit_event
from app.services.indexing import elasticsearch_service, qdrant_service
from app.services.ingestion import run_ingestion_background
from app.services.validation import validate_uploaded_file

logger = logging.getLogger(__name__)
router = APIRouter()

UPLOAD_DIR = settings.upload_dir
MAX_TAGS_RAW_LEN = 4096


@dataclass(slots=True)
class DocumentUploadForm:
    file: Annotated[UploadFile, File(description="PDF, DOCX, or TXT file (max 50MB)")]
    tags: Annotated[str | None, Form(description='JSON string of tags, e.g. {"department": "HR"}')] = None


def _parse_tags(raw_tags: str | None) -> dict[str, str]:
    if not raw_tags:
        return {}
    if len(raw_tags) > MAX_TAGS_RAW_LEN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tags payload exceeds maximum length",
        )
    try:
        parsed = json.loads(raw_tags)
        if not isinstance(parsed, dict) or len(parsed) > 20:
            raise ValueError("Tags must be a JSON object with at most 20 keys")
        sanitized: dict[str, str] = {}
        for k, v in parsed.items():
            if not isinstance(k, str) or not isinstance(v, str) or len(k) > 64 or len(v) > 128:
                raise ValueError("Tag keys and values must be bounded strings")
            sanitized[k.strip()] = v.strip()
        return sanitized
    except (json.JSONDecodeError, ValueError) as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON object for tags",
        ) from err


def _write_upload_file(file_path: Path, upload_file: UploadFile) -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with file_path.open("wb") as out:
        while chunk := upload_file.file.read(65536):
            out.write(chunk)


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a new document (Admin only)",
    dependencies=[Depends(upload_rate_limiter)],
)
async def upload_document(
    request: Request,
    current_user: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    upload_data: Annotated[DocumentUploadForm, Depends()],
    background_tasks: BackgroundTasks,
) -> DocumentUploadResponse:
    """Validate and upload a document for ingestion."""
    file = upload_data.file
    validated = await validate_uploaded_file(file)
    parsed_tags = _parse_tags(upload_data.tags)

    # Decouple disk storage name from user-supplied filename using UUID + validated extension
    doc_id = uuid.uuid4()
    stored_filename = f"{doc_id}{validated.extension}"
    file_path = UPLOAD_DIR / stored_filename

    await asyncio.to_thread(_write_upload_file, file_path, file)

    try:
        document = Document(
            id=doc_id,
            filename=stored_filename,
            original_name=validated.filename,
            file_size=validated.file_size,
            mime_type=validated.mime_type,
            uploader_id=current_user.id,
            tags=parsed_tags,
            status="pending",
        )
        db.add(document)

        await record_audit_event(
            db=db,
            event_data=AuditEventData(
                action_type=AuditAction.DOCUMENT_UPLOAD,
                actor_id=current_user.id,
                actor_email=current_user.email,
                request_metadata={
                    "document_id": str(doc_id),
                    "filename": validated.filename,
                    "file_size": validated.file_size,
                    "mime_type": validated.mime_type,
                    "tags": parsed_tags,
                },
                success=True,
            ),
            request=request,
        )

        await db.commit()
        await db.refresh(document)
    except Exception:
        file_path.unlink(missing_ok=True)
        raise

    background_tasks.add_task(run_ingestion_background, doc_id)
    return DocumentUploadResponse.model_validate(document)


@dataclass(slots=True)
class DocumentQueryParams:
    page: int = Query(1, ge=1, description="Page number")
    page_size: int = Query(20, ge=1, le=100, description="Items per page")
    doc_status: Literal["pending", "processing", "indexed", "failed"] | None = Query(
        None,
        alias="status",
        description="Filter by document status",
    )
    department: str | None = Query(None, max_length=100, description="Filter by department tag")
    sort: Literal["upload_ts:asc", "upload_ts:desc"] = Query(
        "upload_ts:desc",
        description="Sort order: upload_ts:asc or upload_ts:desc",
    )


@router.get(
    "",
    response_model=DocumentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List documents",
)
async def list_documents(
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    params: Annotated[DocumentQueryParams, Depends()],
) -> DocumentListResponse:
    """List non-deleted documents scoped by user role and department permissions."""
    conditions: list[ColumnElement[bool]] = [Document.deleted_at.is_(None)]

    if current_user.role != UserRole.ADMIN:
        conditions.append(Document.status == "indexed")

    allowed_departments = get_allowed_departments(current_user)
    if allowed_departments is not None:
        conditions.append(func.coalesce(Document.tags["department"].as_string(), "General").in_(allowed_departments))

    if params.doc_status:
        conditions.append(Document.status == params.doc_status)
    if params.department:
        conditions.append(func.coalesce(Document.tags["department"].as_string(), "General") == params.department)

    count_stmt = select(func.count()).select_from(Document).where(*conditions)
    total_result = await db.execute(count_stmt)
    total = total_result.scalar_one()

    query = select(Document).where(*conditions)
    if params.sort == "upload_ts:asc":
        query = query.order_by(Document.upload_ts.asc())
    else:
        query = query.order_by(Document.upload_ts.desc())

    offset = (params.page - 1) * params.page_size
    query = query.offset(offset).limit(params.page_size)

    result = await db.execute(query)
    documents = result.scalars().all()

    items = [DocumentResponse.model_validate(doc) for doc in documents]
    return DocumentListResponse(total=total, page=params.page, page_size=params.page_size, items=items)


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    status_code=status.HTTP_200_OK,
    summary="Get document metadata",
)
async def get_document(
    document_id: uuid.UUID,
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentResponse:
    """Retrieve metadata for a single document if authorized for the user's role/department."""
    conditions: list[ColumnElement[bool]] = [
        Document.id == document_id,
        Document.deleted_at.is_(None),
    ]
    if current_user.role != UserRole.ADMIN:
        conditions.append(Document.status == "indexed")

    allowed_departments = get_allowed_departments(current_user)
    if allowed_departments is not None:
        conditions.append(func.coalesce(Document.tags["department"].as_string(), "General").in_(allowed_departments))

    query = select(Document).where(*conditions)
    result = await db.execute(query)
    document = result.scalar_one_or_none()

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )

    return DocumentResponse.model_validate(document)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document (Admin only)",
)
async def delete_document(
    document_id: uuid.UUID,
    request: Request,
    current_user: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """Soft delete a document and purge vectors, BM25 records, and raw source file."""
    query = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
    result = await db.execute(query)
    document = result.scalar_one_or_none()

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )

    # Remove vector points and BM25 records before committing deletion
    try:
        await qdrant_service.delete_document_chunks(document_id)
    except Exception as err:
        logger.warning("Failed to delete Qdrant points for document %s: %s", document_id, err)

    try:
        await elasticsearch_service.delete_document_chunks(document_id)
    except Exception as err:
        logger.warning("Failed to delete Elasticsearch records for document %s: %s", document_id, err)

    # Purge raw unredacted file from disk and remove PostgreSQL chunk rows
    (UPLOAD_DIR / document.filename).unlink(missing_ok=True)
    await db.execute(delete(Chunk).where(Chunk.document_id == document_id))

    document.deleted_at = datetime.now(UTC)
    document.status = "deleted"

    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.DOCUMENT_DELETE,
            actor_id=current_user.id,
            actor_email=current_user.email,
            request_metadata={
                "document_id": str(document.id),
                "filename": document.original_name,
            },
            success=True,
        ),
        request=request,
    )

    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{document_id}/chunks",
    response_model=DocumentChunksResponse,
    status_code=status.HTTP_200_OK,
    summary="List redacted chunks for a document (Admin only)",
)
async def list_document_chunks(
    document_id: uuid.UUID,
    _: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentChunksResponse:
    """Return redacted chunks stored for a non-deleted document for admin inspection."""
    doc_stmt = select(Document.id).where(Document.id == document_id, Document.deleted_at.is_(None))
    if (await db.execute(doc_stmt)).scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )

    chunks_stmt = select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.chunk_index.asc())
    chunks = (await db.execute(chunks_stmt)).scalars().all()
    return DocumentChunksResponse(
        document_id=document_id,
        chunks=[DocumentChunkItem.model_validate(chunk) for chunk in chunks],
    )
