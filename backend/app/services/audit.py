import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_event import AuditEvent


class AuditAction(StrEnum):
    DOCUMENT_UPLOAD = "DOCUMENT_UPLOAD"
    DOCUMENT_DELETE = "DOCUMENT_DELETE"
    QUERY_SUBMITTED = "QUERY_SUBMITTED"
    RESPONSE_GENERATED = "RESPONSE_GENERATED"
    USER_LOGIN = "USER_LOGIN"
    USER_LOGOUT = "USER_LOGOUT"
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
    Record an append-only audit event in PostgreSQL.
    Extracts IP address and User-Agent from Request if not explicitly set.
    """
    ip_address = event_data.ip_address
    user_agent = event_data.user_agent

    if request is not None:
        if ip_address is None and request.client:
            ip_address = request.client.host
        if user_agent is None:
            user_agent = request.headers.get("user-agent")

    event = AuditEvent(
        actor_id=event_data.actor_id,
        actor_email=event_data.actor_email,
        action_type=str(event_data.action_type),
        ip_address=ip_address,
        user_agent=user_agent,
        request_metadata=event_data.request_metadata,
        response_metadata=event_data.response_metadata,
        source_refs=event_data.source_refs,
        success=event_data.success,
        error_detail=event_data.error_detail,
    )

    db.add(event)
    await db.commit()
    await db.refresh(event)
    return event
