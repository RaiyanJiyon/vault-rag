import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.query import SourceCitationResponse


class ConversationCreateResponse(BaseModel):
    id: uuid.UUID
    title: str


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    is_pinned: bool
    created_at: datetime
    updated_at: datetime


class ConversationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=120)
    is_pinned: bool | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        title = value.strip()
        if not title:
            raise ValueError("Chat name cannot be blank")
        return title

    @model_validator(mode="after")
    def require_update_value(self) -> "ConversationUpdate":
        if self.title is None and self.is_pinned is None:
            raise ValueError("Provide a chat name or pin value to update")
        return self


class ConversationListResponse(BaseModel):
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    items: list[ConversationSummary]


class ConversationMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    sources: list[SourceCitationResponse] = Field(default_factory=list)
    confidence_score: int | None = None
    is_refusal: bool = False
    refusal_reason: str | None = None
    latency_ms: int | None = None
    created_at: datetime


class ConversationDetail(BaseModel):
    id: uuid.UUID
    title: str
    is_pinned: bool
    created_at: datetime
    updated_at: datetime
    messages: list[ConversationMessageResponse]
