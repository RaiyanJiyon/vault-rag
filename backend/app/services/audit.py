import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import normalize_ip, resolve_client_ip
from app.models.audit_event import AuditEvent


class AuditAction(StrEnum):
    DOCUMENT_UPLOAD = "DOCUMENT_UPLOAD"
    DOCUMENT_DELETE = "DOCUMENT_DELETE"
    DOCUMENT_INDEXED = "DOCUMENT_INDEXED"
    DOCUMENT_FAILED = "DOCUMENT_FAILED"
    QUERY_SUBMITTED = "QUERY_SUBMITTED"
    RESPONSE_GENERATED = "RESPONSE_GENERATED"
    USER_LOGIN = "USER_LOGIN"
    USER_LOGOUT = "USER_LOGOUT"
    USER_CREATED = "USER_CREATED"
    USER_UPDATED = "USER_UPDATED"
    USER_DEACTIVATED = "USER_DEACTIVATED"
    ACCESS_DENIED = "ACCESS_DENIED"


@dataclass(slots=True)
class AuditEventData:
    action_type: str | AuditAction
    actor_id: uuid.UUID | None = None
    actor_email: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    request_metadata: dict[str, Any] = field(default_factory=dict)
    response_metadata: dict[str, Any] = field(default_factory=dict)
    source_refs: list[Any] = field(default_factory=list)
    success: bool = True
    error_detail: str | None = None


async def record_audit_event(
    db: AsyncSession,
    event_data: AuditEventData,
    request: Request | None = None,
) -> AuditEvent:
    """
    Append an audit event to the caller's database session and flush without committing,
    allowing the route handler to own the transaction boundary.
    """
    safe_ip = normalize_ip(event_data.ip_address)
    user_agent = event_data.user_agent

    if request is not None:
        if event_data.ip_address is None:
            safe_ip = resolve_client_ip(request)
        if user_agent is None:
            user_agent = request.headers.get("user-agent")

    safe_ua = user_agent[:512] if user_agent else None

    event = AuditEvent(
        actor_id=event_data.actor_id,
        actor_email=event_data.actor_email,
        action_type=str(event_data.action_type),
        ip_address=safe_ip,
        user_agent=safe_ua,
        request_metadata=event_data.request_metadata,
        response_metadata=event_data.response_metadata,
        source_refs=event_data.source_refs,
        success=event_data.success,
        error_detail=event_data.error_detail,
    )

    db.add(event)
    await db.flush()
    return event
