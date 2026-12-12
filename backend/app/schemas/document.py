import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    filename: str
    original_name: str
    file_size: int = Field(gt=0)
    mime_type: str
    tags: dict[str, Any] = Field(default_factory=dict)


class DocumentResponse(DocumentBase):
    id: uuid.UUID
    upload_ts: datetime
    uploader_id: uuid.UUID
    status: str
    chunk_count: int | None = Field(default=None, ge=0)
    error_message: str | None = None


class DocumentUploadResponse(DocumentResponse):
    message: str = "Document uploaded. Ingestion pipeline started."


class DocumentListResponse(BaseModel):
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    items: list[DocumentResponse]


class DocumentChunkItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chunk_index: int = Field(ge=0)
    text_redacted: str
    page_number: int | None = None
    section: str | None = None
    token_count: int | None = None


class DocumentChunksResponse(BaseModel):
    document_id: uuid.UUID
    chunks: list[DocumentChunkItem]
