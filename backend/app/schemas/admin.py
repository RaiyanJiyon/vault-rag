import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AuditEventItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: uuid.UUID | None = None
    actor_email: str | None = None
    action_type: str
    timestamp: datetime
    ip_address: str | None = None
    user_agent: str | None = None
    request_metadata: dict[str, Any] = {}
    response_metadata: dict[str, Any] = {}
    source_refs: list[Any] = []
    success: bool
    error_detail: str | None = None


class AuditListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[AuditEventItem]


class RedactionStats(BaseModel):
    total_entities_redacted: int
    by_type: dict[str, int]


class AnalyticsResponse(BaseModel):
    period: str
    query_volume: dict[str, Any]
    top_documents: list[dict[str, Any]]
    redaction_stats: RedactionStats


class ComplianceResponse(BaseModel):
    total_documents: int
    documents_fully_indexed: int
    documents_failed: int
    total_chunks: int
    total_pii_redacted: int
    recent_audit_events: list[dict[str, Any]]
