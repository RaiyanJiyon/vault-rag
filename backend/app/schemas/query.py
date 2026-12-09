import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

RetrievalStrategy = Literal["semantic", "keyword", "hybrid"]


class QueryOptions(BaseModel):
    top_k: int = Field(default=5, ge=1, le=20)
    retrieval_strategy: RetrievalStrategy = Field(default="hybrid")
    rerank: bool = Field(default=False)
    stream: bool = Field(default=False)


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    options: QueryOptions = Field(default_factory=QueryOptions)
    conversation_id: uuid.UUID | None = None
    replace_message_id: uuid.UUID | None = None

    @field_validator("query")
    @classmethod
    def validate_non_blank_query(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Query must not be blank or whitespace only")
        return stripped


class SourceCitationResponse(BaseModel):
    document_id: str
    document_filename: str
    chunk_index: int
    page_number: int | None = None
    section: str | None = None
    relevance_score: float


class QueryResponse(BaseModel):
    query_id: str
    answer: str
    confidence_score: int | None = None
    is_refusal: bool = False
    refusal_reason: str | None = None
    sources: list[SourceCitationResponse] = Field(default_factory=list)
    retrieval_metadata: dict[str, Any] = Field(default_factory=dict)
