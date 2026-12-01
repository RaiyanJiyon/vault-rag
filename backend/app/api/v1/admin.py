import asyncio
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import AdminUser
from app.core.security import hash_password
from app.models.audit_event import AuditEvent
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.user import User
from app.schemas.admin import (
    AnalyticsResponse,
    AuditEventItem,
    AuditListResponse,
    ComplianceResponse,
    RedactionStats,
)
from app.schemas.user import (
    UserCreate,
    UserDetailResponse,
    UserListResponse,
    UserUpdate,
)

router = APIRouter()


@dataclass(slots=True)
class AuditQueryParams:
    actor_id: uuid.UUID | None = Query(None, description="Filter by actor ID")
    action_type: str | None = Query(None, description="Filter by action type")
    from_ts: datetime | None = Query(None, description="Start timestamp filter")
    to_ts: datetime | None = Query(None, description="End timestamp filter")
    page: int = Query(1, ge=1, description="Page number")
    page_size: int = Query(50, ge=1, le=100, description="Items per page")


@router.get(
    "/users",
    response_model=UserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all users (Admin only)",
)
async def list_users(
    _: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserListResponse:
    """Retrieve a list of all users."""
    count_stmt = select(func.count()).select_from(User)
    total_result = await db.execute(count_stmt)
    total = total_result.scalar_one()

    query = select(User).order_by(User.created_at.desc())
    result = await db.execute(query)
    users = result.scalars().all()

    items = [UserDetailResponse.model_validate(u) for u in users]
    return UserListResponse(total=total, items=items)


@router.post(
    "/users",
    response_model=UserDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user (Admin only)",
)
async def create_user(
    user_in: UserCreate,
    _: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserDetailResponse:
    """Create a new user account with a hashed password."""
    existing_stmt = select(User).where(User.email == str(user_in.email))
    existing = await db.execute(existing_stmt)
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User with email '{user_in.email}' already exists",
        )

    hashed_pw = await asyncio.to_thread(hash_password, user_in.password)
    user = User(
        email=str(user_in.email),
        password_hash=hashed_pw,
        role=user_in.role,
        is_active=True,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as err:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User with email '{user_in.email}' already exists",
        ) from err
    await db.refresh(user)

    return UserDetailResponse.model_validate(user)


@router.patch(
    "/users/{user_id}",
    response_model=UserDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Update user role or active status (Admin only)",
)
async def update_user(
    user_id: uuid.UUID,
    user_update: UserUpdate,
    current_user: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserDetailResponse:
    """Update a user's role or active status."""
    if user_id == current_user.id:
        if user_update.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate your own admin account",
            )
        if user_update.role is not None and user_update.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot demote your own admin account",
            )

    stmt = select(User).where(User.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found",
        )

    if user_update.role is not None:
        user.role = user_update.role
    if user_update.is_active is not None:
        user.is_active = user_update.is_active

    await db.commit()
    await db.refresh(user)

    return UserDetailResponse.model_validate(user)


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate a user (Admin only)",
)
async def deactivate_user(
    user_id: uuid.UUID,
    current_user: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """Deactivate (soft-delete) a user account."""
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own admin account",
        )

    stmt = select(User).where(User.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found",
        )

    user.is_active = False
    await db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/audit",
    response_model=AuditListResponse,
    status_code=status.HTTP_200_OK,
    summary="Query audit event log (Admin only)",
)
async def list_audit_events(
    _: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    params: Annotated[AuditQueryParams, Depends()],
) -> AuditListResponse:
    """Retrieve immutable audit events with optional filtering and pagination."""
    query = select(AuditEvent)
    count_stmt = select(func.count()).select_from(AuditEvent)

    if params.actor_id:
        query = query.where(AuditEvent.actor_id == params.actor_id)
        count_stmt = count_stmt.where(AuditEvent.actor_id == params.actor_id)
    if params.action_type:
        query = query.where(AuditEvent.action_type == params.action_type)
        count_stmt = count_stmt.where(AuditEvent.action_type == params.action_type)
    if params.from_ts:
        query = query.where(AuditEvent.timestamp >= params.from_ts)
        count_stmt = count_stmt.where(AuditEvent.timestamp >= params.from_ts)
    if params.to_ts:
        query = query.where(AuditEvent.timestamp <= params.to_ts)
        count_stmt = count_stmt.where(AuditEvent.timestamp <= params.to_ts)

    total_res = await db.execute(count_stmt)
    total = total_res.scalar_one()

    offset = (params.page - 1) * params.page_size
    query = query.order_by(AuditEvent.timestamp.desc()).offset(offset).limit(params.page_size)

    result = await db.execute(query)
    events = result.scalars().all()

    items = [
        AuditEventItem(
            id=ev.id,
            actor_id=ev.actor_id,
            actor_email=ev.actor_email,
            action_type=ev.action_type,
            timestamp=ev.timestamp,
            ip_address=str(ev.ip_address) if ev.ip_address else None,
            user_agent=ev.user_agent,
            request_metadata=ev.request_metadata or {},
            response_metadata=ev.response_metadata or {},
            source_refs=ev.source_refs or [],
            success=ev.success,
            error_detail=ev.error_detail,
        )
        for ev in events
    ]

    return AuditListResponse(total=total, page=params.page, page_size=params.page_size, items=items)


@router.get(
    "/compliance",
    response_model=ComplianceResponse,
    status_code=status.HTTP_200_OK,
    summary="Compliance summary (Admin only)",
)
async def get_compliance_summary(
    _: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ComplianceResponse:
    """Provide high-level compliance indicators: indexed docs, chunks, PII redactions, and recent events."""
    total_docs_res = await db.execute(select(func.count()).select_from(Document).where(Document.deleted_at.is_(None)))
    total_docs = total_docs_res.scalar_one()

    indexed_docs_res = await db.execute(select(func.count()).select_from(Document).where(Document.status == "indexed", Document.deleted_at.is_(None)))
    indexed_docs = indexed_docs_res.scalar_one()

    failed_docs_res = await db.execute(select(func.count()).select_from(Document).where(Document.status == "failed", Document.deleted_at.is_(None)))
    failed_docs = failed_docs_res.scalar_one()

    chunks_res = await db.execute(select(func.count()).select_from(Chunk))
    total_chunks = chunks_res.scalar_one()

    all_chunks_stmt = select(Chunk.text_redacted)
    chunks_data = await db.execute(all_chunks_stmt)
    pii_pattern = re.compile(r"<([A-Z0-9_]+)_\d+>")
    total_pii = 0
    for (text,) in chunks_data:
        if text:
            total_pii += len(pii_pattern.findall(text))

    recent_events_stmt = select(AuditEvent).order_by(AuditEvent.timestamp.desc()).limit(10)
    recent_events_res = await db.execute(recent_events_stmt)
    recent_events = [
        {
            "id": str(ev.id),
            "action_type": ev.action_type,
            "timestamp": ev.timestamp.isoformat(),
            "actor_email": ev.actor_email,
            "success": ev.success,
        }
        for ev in recent_events_res.scalars().all()
    ]

    return ComplianceResponse(
        total_documents=total_docs,
        documents_fully_indexed=indexed_docs,
        documents_failed=failed_docs,
        total_chunks=total_chunks,
        total_pii_redacted=total_pii,
        recent_audit_events=recent_events,
    )


@router.get(
    "/analytics",
    response_model=AnalyticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Admin analytics overview (Admin only)",
)
async def get_analytics(
    _: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    period: Annotated[str, Query(pattern="^(day|week|month)$")] = "week",
) -> AnalyticsResponse:
    """Retrieve query volume and redaction breakdown for the specified period."""
    now = datetime.now(UTC)
    delta_days = 1 if period == "day" else (7 if period == "week" else 30)
    since = now - timedelta(days=delta_days)

    q_stmt = (
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.action_type == "QUERY_SUBMITTED",
            AuditEvent.timestamp >= since,
        )
    )
    total_queries = (await db.execute(q_stmt)).scalar_one()

    all_chunks_stmt = select(Chunk.text_redacted)
    chunks_data = await db.execute(all_chunks_stmt)
    pii_pattern = re.compile(r"<([A-Z0-9_]+)_\d+>")
    by_type: dict[str, int] = {}
    total_redacted = 0
    for (text,) in chunks_data:
        if text:
            matches = pii_pattern.findall(text)
            for entity_type in matches:
                by_type[entity_type] = by_type.get(entity_type, 0) + 1
                total_redacted += 1

    docs_stmt = select(Document.id, Document.original_name).where(Document.deleted_at.is_(None)).limit(5)
    top_docs_res = await db.execute(docs_stmt)
    top_docs = [{"document_id": str(doc_id), "filename": name, "query_hits": 1} for doc_id, name in top_docs_res.all()]

    return AnalyticsResponse(
        period=period,
        query_volume={
            "total": total_queries,
            "period": period,
        },
        top_documents=top_docs,
        redaction_stats=RedactionStats(
            total_entities_redacted=total_redacted,
            by_type=by_type,
        ),
    )
