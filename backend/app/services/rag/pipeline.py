import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.metrics import metrics
from app.models.document import Document
from app.services.guardrails import (
    DEFAULT_REFUSAL_MESSAGE,
    REFUSAL_REASON_SENSITIVE,
    contains_sensitive_leak,
    sensitive_query_guard,
)
from app.services.rag.answer_validation import generate_grounded_answer, select_used_chunks
from app.services.rag.confidence import calculate_confidence_score
from app.services.rag.llm import OllamaService, ollama_service
from app.services.rag.prompt import build_rag_prompt
from app.services.retrieval import RetrievalStrategy, RetrievedChunk, RetrieverService, retriever_service

INSUFFICIENT_CONTEXT_ANSWER = "I cannot find sufficient information in the available documents to answer this question."
logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SourceCitation:
    document_id: str
    document_filename: str
    chunk_index: int
    relevance_score: float
    page_number: int | None = None
    section: str | None = None


@dataclass(slots=True)
class RAGResult:
    query_id: str
    answer: str
    confidence_score: int | None
    is_refusal: bool
    sources: list[SourceCitation]
    retrieval_metadata: dict[str, Any] = field(default_factory=dict)
    refusal_reason: str | None = None


async def resolve_authorized_documents(
    chunks: list[RetrievedChunk],
    db: AsyncSession,
    allowed_departments: list[str] | None = None,
) -> tuple[list[RetrievedChunk], dict[str, str]]:
    """
    Resolve active, indexed, and department-authorized document filenames from PostgreSQL.
    Excludes soft-deleted, non-indexed, or unauthorized documents as defense-in-depth.
    """
    doc_ids: set[uuid.UUID] = set()
    for chunk in chunks:
        if not chunk.document_id:
            continue
        try:
            doc_ids.add(uuid.UUID(chunk.document_id))
        except ValueError:
            continue

    doc_filename_map: dict[str, str] = {}
    if doc_ids:
        conditions = [
            Document.id.in_(doc_ids),
            Document.deleted_at.is_(None),
            Document.status == "indexed",
        ]
        if allowed_departments is not None:
            if not allowed_departments:
                return [], {}
            conditions.append(func.coalesce(Document.tags["department"].as_string(), "General").in_(allowed_departments))

        stmt = select(Document.id, Document.original_name).where(*conditions)
        result = await db.execute(stmt)
        for row in result.all():
            doc_filename_map[str(row[0])] = row[1]

    authorized_chunks = [c for c in chunks if c.document_id in doc_filename_map]
    return authorized_chunks, doc_filename_map


_FOLLOWUP_PRONOUN_RE = re.compile(r"\b(?:it|they|them|their|that|those|this|these|there)\b", re.IGNORECASE)


def build_retrieval_query(query: str, history: list[tuple[str, str]] | None) -> str:
    """Enrich short or pronoun-heavy follow-up queries with the previous user topic for retrieval."""
    if not history:
        return query
    words = query.split()
    if len(words) > 8 and not _FOLLOWUP_PRONOUN_RE.search(query):
        return query
    for role, content in reversed(history):
        if role == "user" and content.strip():
            return f"{content.strip()} {query}".strip()
    return query


class RAGPipeline:
    """Orchestrates sensitive query checks, RBAC-scoped hybrid retrieval, prompt generation, and LLM inference."""

    def __init__(
        self,
        retriever: RetrieverService = retriever_service,
        llm: OllamaService = ollama_service,
    ) -> None:
        self.retriever = retriever
        self.llm = llm

    async def execute(  # noqa: PLR0913
        self,
        query: str,
        db: AsyncSession,
        *,
        top_k: int = 5,
        strategy: RetrievalStrategy = "hybrid",
        allowed_departments: list[str] | None = None,
        rerank: bool = False,
        history: list[tuple[str, str]] | None = None,
    ) -> RAGResult:
        query_id = str(uuid.uuid4())
        start_time = time.perf_counter()

        # 1. Input guardrail check (FR-AI-006 / S4-06)
        guard_result = sensitive_query_guard.evaluate(query)
        if guard_result.is_sensitive:
            metrics.rag_queries_total.inc(strategy=strategy, outcome="refusal_input")
            metrics.rag_query_duration_seconds.observe(time.perf_counter() - start_time, strategy=strategy)
            return RAGResult(
                query_id=query_id,
                answer=guard_result.refusal_message or DEFAULT_REFUSAL_MESSAGE,
                confidence_score=None,
                is_refusal=True,
                refusal_reason=guard_result.refusal_reason,
                sources=[],
                retrieval_metadata={"strategy": strategy, "chunks_retrieved": 0, "reranked": False},
            )

        # 2. RBAC-scoped retrieval phase
        retrieval_query = build_retrieval_query(query, history)
        candidate_k = max(top_k * 3, 15) if rerank else top_k
        retrieval_start = time.perf_counter()
        if strategy == "semantic":
            raw_chunks = await self.retriever.retrieve_semantic(
                retrieval_query,
                top_k=candidate_k,
                allowed_departments=allowed_departments,
            )
        elif strategy == "keyword":
            raw_chunks = await self.retriever.retrieve_keyword(
                retrieval_query,
                top_k=candidate_k,
                allowed_departments=allowed_departments,
            )
        else:
            raw_chunks = await self.retriever.retrieve_hybrid(
                retrieval_query,
                top_k=candidate_k,
                allowed_departments=allowed_departments,
            )
        if rerank and raw_chunks:
            raw_chunks = await self.retriever.rerank_chunks(retrieval_query, raw_chunks, top_k=top_k)
        retrieval_latency_ms = round((time.perf_counter() - retrieval_start) * 1000)

        # 3. Resolve authorized, active, indexed documents from DB
        chunks, doc_filename_map = await resolve_authorized_documents(
            raw_chunks,
            db=db,
            allowed_departments=allowed_departments,
        )

        # Short-circuit when no authorized chunks are found (do not invoke LLM on empty context)
        if not chunks:
            total_elapsed = time.perf_counter() - start_time
            total_latency_ms = round(total_elapsed * 1000)
            metrics.rag_queries_total.inc(strategy=strategy, outcome="insufficient_context")
            metrics.rag_query_duration_seconds.observe(total_elapsed, strategy=strategy)
            return RAGResult(
                query_id=query_id,
                answer=INSUFFICIENT_CONTEXT_ANSWER,
                confidence_score=0,
                is_refusal=False,
                sources=[],
                retrieval_metadata={
                    "strategy": strategy,
                    "chunks_retrieved": 0,
                    "reranked": rerank,
                    "latency_ms": {
                        "retrieval": retrieval_latency_ms,
                        "llm_inference": 0,
                        "total": total_latency_ms,
                    },
                },
            )

        # 4. LLM Inference (S4-04) with quantity/placeholder grounding validation
        prompt = build_rag_prompt(query=query, chunks=chunks, history=history)
        llm_start = time.perf_counter()
        answer = await generate_grounded_answer(
            generate=lambda p: self.llm.generate(prompt=p),
            prompt=prompt,
            chunks=chunks,
        )
        llm_latency_ms = round((time.perf_counter() - llm_start) * 1000)
        total_latency_ms = round((time.perf_counter() - start_time) * 1000)

        # 5. Post-generation output guardrail check
        total_elapsed = time.perf_counter() - start_time
        if contains_sensitive_leak(answer):
            metrics.rag_queries_total.inc(strategy=strategy, outcome="refusal_output")
            metrics.rag_query_duration_seconds.observe(total_elapsed, strategy=strategy)
            return RAGResult(
                query_id=query_id,
                answer=DEFAULT_REFUSAL_MESSAGE,
                confidence_score=None,
                is_refusal=True,
                refusal_reason=REFUSAL_REASON_SENSITIVE,
                sources=[],
                retrieval_metadata={
                    "strategy": strategy,
                    "chunks_retrieved": len(chunks),
                    "reranked": rerank,
                    "latency_ms": {
                        "retrieval": retrieval_latency_ms,
                        "llm_inference": llm_latency_ms,
                        "total": total_latency_ms,
                    },
                },
            )

        # 6. Grounded source attribution & confidence scoring over used chunks only
        used_chunks = select_used_chunks(answer, chunks)
        sources = [
            SourceCitation(
                document_id=c.document_id,
                document_filename=doc_filename_map[c.document_id],
                chunk_index=c.chunk_index,
                page_number=c.page_number,
                section=c.section,
                relevance_score=c.score,
            )
            for c in used_chunks
        ]
        confidence = calculate_confidence_score(query=query, chunks=used_chunks) if used_chunks else 0

        metrics.rag_queries_total.inc(strategy=strategy, outcome="answered")
        metrics.rag_query_duration_seconds.observe(total_elapsed, strategy=strategy)
        return RAGResult(
            query_id=query_id,
            answer=answer,
            confidence_score=confidence,
            is_refusal=False,
            sources=sources,
            retrieval_metadata={
                "strategy": strategy,
                "chunks_retrieved": len(chunks),
                "reranked": rerank,
                "latency_ms": {
                    "retrieval": retrieval_latency_ms,
                    "llm_inference": llm_latency_ms,
                    "total": total_latency_ms,
                },
            },
        )


rag_pipeline = RAGPipeline()
