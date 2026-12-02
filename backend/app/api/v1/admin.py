import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import AdminUser
from app.core.security import hash_password
from app.models.audit_event import AuditEvent
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.redaction_log import RedactionLog
from app.models.user import User
from app.schemas.admin import (
    AnalyticsResponse,
    AuditEventItem,
    AuditListResponse,
    ComplianceResponse,
    QueryVolumeStats,
    RecentAuditEventItem,
    RedactionStats,
    TopDocumentItem,
)
from app.schemas.user import (
    UserCreate,
    UserDetailResponse,
    UserListResponse,
    UserUpdate,
)
from app.services.audit import AuditAction, AuditEventData, record_audit_event

router = APIRouter()


@dataclass(slots=True)
class AuditQueryParams:
    actor_id: uuid.UUID | None = Query(None, description="Filter by actor ID")
    action_type: str | None = Query(None, max_length=100, description="Filter by action type")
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
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
) -> UserListResponse:
    """Retrieve a paginated list of users."""
    count_stmt = select(func.count()).select_from(User)
    total_result = await db.execute(count_stmt)
    total = total_result.scalar_one()

    offset = (page - 1) * page_size
    query = select(User).order_by(User.created_at.desc()).offset(offset).limit(page_size)
    result = await db.execute(query)
    users = result.scalars().all()

    items = [UserDetailResponse.model_validate(u) for u in users]
    return UserListResponse(total=total, page=page, page_size=page_size, items=items)


@router.post(
    "/users",
    response_model=UserDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user (Admin only)",
)
async def create_user(
    user_in: UserCreate,
    request: Request,
    current_user: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserDetailResponse:
    """Create a new user account with an Argon2id password hash and audit log."""
    normalized_email = str(user_in.email).strip().lower()
    existing_stmt = select(User).where(User.email == normalized_email)
    existing = await db.execute(existing_stmt)
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User with email '{normalized_email}' already exists",
        )

    hashed_pw = await asyncio.to_thread(hash_password, user_in.password)
    user = User(
        id=uuid.uuid4(),
        email=normalized_email,
        password_hash=hashed_pw,
        role=user_in.role,
        is_active=True,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as err:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User with email '{normalized_email}' already exists",
        ) from err

    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.USER_CREATED,
            actor_id=current_user.id,
            actor_email=current_user.email,
            request_metadata={"target_user_id": str(user.id), "target_email": user.email, "role": user.role},
            success=True,
        ),
        request=request,
    )
    await db.commit()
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
    request: Request,
    current_user: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserDetailResponse:
    """Update a user's role or active status with self-lockout protection and audit logging."""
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

    changes: dict[str, object] = {}
    if user_update.role is not None:
        changes["old_role"] = user.role
        changes["new_role"] = user_update.role
        user.role = user_update.role
    if user_update.is_active is not None:
        changes["old_is_active"] = user.is_active
        changes["new_is_active"] = user_update.is_active
        user.is_active = user_update.is_active

    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.USER_UPDATED,
            actor_id=current_user.id,
            actor_email=current_user.email,
            request_metadata={"target_user_id": str(user.id), **changes},
            success=True,
        ),
        request=request,
    )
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
    request: Request,
    current_user: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """Deactivate (soft-delete) a user account and record an audit event."""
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
    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.USER_DEACTIVATED,
            actor_id=current_user.id,
            actor_email=current_user.email,
            request_metadata={"target_user_id": str(user.id), "target_email": user.email},
            success=True,
        ),
        request=request,
    )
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
    if params.from_ts and params.to_ts and params.from_ts > params.to_ts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="'from_ts' must be less than or equal to 'to_ts'",
        )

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

    items = [AuditEventItem.model_validate(ev) for ev in events]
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
    """Provide SQL-aggregated compliance indicators across active non-deleted documents."""
    total_docs_res = await db.execute(select(func.count()).select_from(Document).where(Document.deleted_at.is_(None)))
    total_docs = total_docs_res.scalar_one()

    indexed_docs_res = await db.execute(select(func.count()).select_from(Document).where(Document.status == "indexed", Document.deleted_at.is_(None)))
    indexed_docs = indexed_docs_res.scalar_one()

    failed_docs_res = await db.execute(select(func.count()).select_from(Document).where(Document.status == "failed", Document.deleted_at.is_(None)))
    failed_docs = failed_docs_res.scalar_one()

    chunks_res = await db.execute(select(func.count()).select_from(Chunk).join(Document, Chunk.document_id == Document.id).where(Document.deleted_at.is_(None)))
    total_chunks = chunks_res.scalar_one()

    pii_res = await db.execute(select(func.count()).select_from(RedactionLog).join(Document, RedactionLog.document_id == Document.id).where(Document.deleted_at.is_(None)))
    total_pii = pii_res.scalar_one()

    recent_events_stmt = select(AuditEvent).order_by(AuditEvent.timestamp.desc()).limit(10)
    recent_events_res = await db.execute(recent_events_stmt)
    recent_events = [
        RecentAuditEventItem(
            id=str(ev.id),
            action_type=ev.action_type,
            timestamp=ev.timestamp.isoformat(),
            actor_email=ev.actor_email,
            success=ev.success,
        )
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
    """Retrieve time-windowed query volume, redaction breakdown, and real document hit counts."""
    now = datetime.now(UTC)
    delta_days = 1 if period == "day" else (7 if period == "week" else 30)
    since = now - timedelta(days=delta_days)

    q_stmt = (
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.action_type == AuditAction.QUERY_SUBMITTED,
            AuditEvent.timestamp >= since,
        )
    )
    total_queries = (await db.execute(q_stmt)).scalar_one()

    redaction_stmt = (
        select(RedactionLog.entity_type, func.count(RedactionLog.id))
        .join(Document, RedactionLog.document_id == Document.id)
        .where(Document.deleted_at.is_(None), RedactionLog.detected_at >= since)
        .group_by(RedactionLog.entity_type)
    )
    redaction_rows = (await db.execute(redaction_stmt)).all()
    by_type: dict[str, int] = {str(entity_type): int(count) for entity_type, count in redaction_rows}
    total_redacted = sum(by_type.values())

    # Aggregate real top_documents from RESPONSE_GENERATED audit source_refs within the period
    refs_stmt = select(AuditEvent.source_refs).where(
        AuditEvent.action_type == AuditAction.RESPONSE_GENERATED,
        AuditEvent.timestamp >= since,
    )
    refs_rows = (await db.execute(refs_stmt)).all()
    doc_hit_counts: dict[str, int] = {}
    for (source_refs,) in refs_rows:
        if not isinstance(source_refs, list):
            continue
        seen_in_query: set[str] = set()
        for ref in source_refs:
            if isinstance(ref, dict) and isinstance(ref.get("document_id"), str):
                seen_in_query.add(ref["document_id"])
        for doc_id_str in seen_in_query:
            doc_hit_counts[doc_id_str] = doc_hit_counts.get(doc_id_str, 0) + 1

    top_docs: list[TopDocumentItem] = []
    if doc_hit_counts:
        valid_uuids: list[uuid.UUID] = []
        for k in doc_hit_counts:
            try:
                valid_uuids.append(uuid.UUID(k))
            except ValueError:
                continue
        if valid_uuids:
            docs_stmt = select(Document.id, Document.original_name).where(
                Document.id.in_(valid_uuids),
                Document.deleted_at.is_(None),
            )
            active_docs = {str(doc_id): name for doc_id, name in (await db.execute(docs_stmt)).all()}
            ranked = sorted(
                ((doc_id, hits) for doc_id, hits in doc_hit_counts.items() if doc_id in active_docs),
                key=lambda item: item[1],
                reverse=True,
            )[:5]
            top_docs = [TopDocumentItem(document_id=doc_id, filename=active_docs[doc_id], query_hits=hits) for doc_id, hits in ranked]

    period_literal: str = period
    return AnalyticsResponse(
        period=period_literal,  # type: ignore[arg-type]
        query_volume=QueryVolumeStats(total=total_queries, period=period_literal),  # type: ignore[arg-type]
        top_documents=top_docs,
        redaction_stats=RedactionStats(
            total_entities_redacted=total_redacted,
            by_type=by_type,
        ),
    )
