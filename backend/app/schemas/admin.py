import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _coerce_ip_str(v: object) -> str | None:
    if v is None:
        return None
    return str(v)


IpStr = Annotated[str | None, BeforeValidator(_coerce_ip_str)]


class AuditEventItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: uuid.UUID | None = None
    actor_email: str | None = None
    action_type: str
    timestamp: datetime
    ip_address: IpStr = None
    user_agent: str | None = None
    request_metadata: dict[str, Any] = Field(default_factory=dict)
    response_metadata: dict[str, Any] = Field(default_factory=dict)
    source_refs: list[Any] = Field(default_factory=list)
    success: bool
    error_detail: str | None = None


class AuditListResponse(BaseModel):
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    items: list[AuditEventItem]


class RedactionStats(BaseModel):
    total_entities_redacted: int = Field(ge=0)
    by_type: dict[str, int] = Field(default_factory=dict)


class QueryVolumeStats(BaseModel):
    total: int = Field(ge=0)
    period: Literal["day", "week", "month"]


class TopDocumentItem(BaseModel):
    document_id: str
    filename: str
    query_hits: int = Field(ge=0)


class RecentAuditEventItem(BaseModel):
    id: str
    action_type: str
    timestamp: str
    actor_email: str | None = None
    success: bool


class AnalyticsResponse(BaseModel):
    period: Literal["day", "week", "month"]
    query_volume: QueryVolumeStats
    top_documents: list[TopDocumentItem]
    redaction_stats: RedactionStats


class ComplianceResponse(BaseModel):
    total_documents: int = Field(ge=0)
    documents_fully_indexed: int = Field(ge=0)
    documents_failed: int = Field(ge=0)
    total_chunks: int = Field(ge=0)
    total_pii_redacted: int = Field(ge=0)
    recent_audit_events: list[RecentAuditEventItem]
