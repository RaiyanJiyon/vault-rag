import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Document(Base, TimestampMixin):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'indexed', 'failed', 'deleted')",
            name="check_documents_status",
        ),
        CheckConstraint("file_size > 0", name="check_documents_file_size_positive"),
        CheckConstraint("chunk_count IS NULL OR chunk_count >= 0", name="check_documents_chunk_count_non_negative"),
        CheckConstraint(
            "(status = 'deleted' AND deleted_at IS NOT NULL) OR (status <> 'deleted' AND deleted_at IS NULL)",
            name="check_documents_deleted_consistency",
        ),
        Index("idx_documents_uploader", "uploader_id"),
        Index("idx_documents_status", "status"),
        Index("idx_documents_upload_ts", "upload_ts"),
        Index("idx_documents_deleted_at", "deleted_at"),
        Index(
            "idx_documents_active_status_upload",
            "status",
            "upload_ts",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "idx_documents_tags_department",
            text("(tags ->> 'department')"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_documents_tags", "tags", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    original_name: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    upload_ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
    )
    uploader_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    tags: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending", server_default="pending", nullable=False)
    chunk_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
