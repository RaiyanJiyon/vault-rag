import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    filename: str
    file_size: int
    mime_type: str
    tags: dict[str, Any] = Field(default_factory=dict)


class DocumentResponse(DocumentBase):
    id: uuid.UUID
    upload_ts: datetime
    uploader_id: uuid.UUID
    status: str
    chunk_count: int | None = None
    error_message: str | None = None


class DocumentUploadResponse(DocumentResponse):
    message: str = "Document uploaded. Ingestion pipeline started."


class DocumentListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[DocumentResponse]
