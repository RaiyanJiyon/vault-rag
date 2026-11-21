import json
import uuid
from asyncio.log import logger
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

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
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import CurrentUser
from app.core.permissions import AdminUser
from app.models.document import Document
from app.schemas.document import (
    DocumentListResponse,
    DocumentResponse,
    DocumentUploadResponse,
)
from app.services.audit import AuditAction, AuditEventData, record_audit_event
from app.services.indexing import elasticsearch_service, qdrant_service
from app.services.ingestion import run_ingestion_background
from app.services.validation import validate_uploaded_file

router = APIRouter()

UPLOAD_DIR = Path("uploads")


@dataclass(slots=True)
class DocumentUploadForm:
    file: Annotated[UploadFile, File(description="PDF, DOCX, or TXT file (max 50MB)")]
    tags: Annotated[str | None, Form(description='JSON string of tags, e.g. {"department": "HR"}')] = None


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a new document (Admin only)",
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
    tags = upload_data.tags

    # 1. Validate file (type, MIME, magic bytes, size)
    validated = await validate_uploaded_file(file)

    # 2. Parse optional tags JSON
    parsed_tags: dict[str, Any] = {}
    if tags:
        try:
            parsed_tags = json.loads(tags)
            if not isinstance(parsed_tags, dict):
                raise ValueError("Tags must be a JSON object")
        except (json.JSONDecodeError, ValueError) as err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid JSON for tags: {err}",
            ) from err

    # 3. Save file to disk
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    doc_id = uuid.uuid4()
    stored_filename = f"{doc_id}_{validated.filename}"
    file_path = UPLOAD_DIR / stored_filename

    content = await file.read()
    file_path.write_bytes(content)

    # 4. Create database record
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

    # 5. Record audit event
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

    # 6. Schedule async ingestion background pipeline
    background_tasks.add_task(run_ingestion_background, doc_id)

    return DocumentUploadResponse.model_validate(document)


@dataclass(slots=True)
class DocumentQueryParams:
    page: int = Query(1, ge=1, description="Page number")
    page_size: int = Query(20, ge=1, le=100, description="Items per page")
    doc_status: str | None = Query(None, alias="status", description="Filter by document status")
    department: str | None = Query(None, description="Filter by department tag")
    sort: str = Query("upload_ts:desc", description="Sort order: upload_ts:asc or upload_ts:desc")


@router.get(
    "",
    response_model=DocumentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List documents",
)
async def list_documents(
    _: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    params: Annotated[DocumentQueryParams, Depends()],
) -> DocumentListResponse:
    """List all non-deleted documents with pagination and filtering."""
    conditions: list[ColumnElement[bool]] = [Document.deleted_at.is_(None)]

    if params.doc_status:
        conditions.append(Document.status == params.doc_status)
    if params.department:
        conditions.append(Document.tags["department"].as_string() == params.department)

    # Count total
    count_stmt = select(func.count()).select_from(Document).where(*conditions)
    total_result = await db.execute(count_stmt)
    total = total_result.scalar_one()

    # Query items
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
    _: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentResponse:
    """Retrieve metadata for a single document."""
    query = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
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
    """Soft delete a document (sets deleted_at and status='deleted')."""
    query = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
    result = await db.execute(query)
    document = result.scalar_one_or_none()

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )

    document.deleted_at = datetime.now(UTC)
    document.status = "deleted"

    # Record audit event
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

    # Remove vector points from Qdrant
    try:
        await qdrant_service.delete_document_chunks(document_id)
    except Exception as err:
        logger.warning("Failed to delete Qdrant points for document %s: %s", document_id, err)

    # Remove BM25 records from Elasticsearch
    try:
        await elasticsearch_service.delete_document_chunks(document_id)
    except Exception as err:
        logger.warning("Failed to delete Elasticsearch records for document %s: %s", document_id, err)

    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
