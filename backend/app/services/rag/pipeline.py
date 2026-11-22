import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.services.guardrails import sensitive_query_guard
from app.services.rag.confidence import calculate_confidence_score
from app.services.rag.llm import OllamaService, ollama_service
from app.services.rag.prompt import build_rag_prompt
from app.services.retrieval import RetrievalStrategy, RetrieverService, retriever_service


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


class RAGPipeline:
    """Orchestrates sensitive query checks, hybrid retrieval, prompt generation, and LLM inference."""

    def __init__(
        self,
        retriever: RetrieverService = retriever_service,
        llm: OllamaService = ollama_service,
    ) -> None:
        self.retriever = retriever
        self.llm = llm

    async def execute(
        self,
        query: str,
        db: AsyncSession,
        top_k: int = 5,
        strategy: RetrievalStrategy = "hybrid",
    ) -> RAGResult:
        query_id = str(uuid.uuid4())
        start_time = time.perf_counter()

        # 1. Guardrail check (FR-AI-006 / S4-06)
        guard_result = sensitive_query_guard.evaluate(query)
        if guard_result.is_sensitive:
            return RAGResult(
                query_id=query_id,
                answer=guard_result.refusal_message or "This information is confidential.",
                confidence_score=None,
                is_refusal=True,
                refusal_reason=guard_result.refusal_reason,
                sources=[],
                retrieval_metadata={"strategy": strategy, "chunks_retrieved": 0},
            )

        # 2. Retrieval phase
        retrieval_start = time.perf_counter()
        if strategy == "semantic":
            chunks = await self.retriever.retrieve_semantic(query, top_k=top_k)
        elif strategy == "keyword":
            chunks = await self.retriever.retrieve_keyword(query, top_k=top_k)
        else:
            chunks = await self.retriever.retrieve_hybrid(query, top_k=top_k)
        retrieval_latency_ms = round((time.perf_counter() - retrieval_start) * 1000)

        # 3. Resolve document filenames from DB
        doc_ids = {uuid.UUID(c.document_id) for c in chunks if c.document_id}
        doc_filename_map: dict[str, str] = {}
        if doc_ids:
            stmt = select(Document.id, Document.original_name).where(Document.id.in_(doc_ids))
            result = await db.execute(stmt)
            for row in result.all():
                doc_filename_map[str(row[0])] = row[1]

        sources = [
            SourceCitation(
                document_id=c.document_id,
                document_filename=doc_filename_map.get(c.document_id, "unknown_document"),
                chunk_index=c.chunk_index,
                page_number=c.page_number,
                section=c.section,
                relevance_score=c.score,
            )
            for c in chunks
        ]

        # 4. Confidence scoring (S4-07)
        confidence = calculate_confidence_score(query=query, chunks=chunks)

        # 5. LLM Inference (S4-04)
        prompt = build_rag_prompt(query=query, chunks=chunks)
        llm_start = time.perf_counter()
        answer = await self.llm.generate(prompt=prompt)
        llm_latency_ms = round((time.perf_counter() - llm_start) * 1000)
        total_latency_ms = round((time.perf_counter() - start_time) * 1000)

        return RAGResult(
            query_id=query_id,
            answer=answer,
            confidence_score=confidence,
            is_refusal=False,
            sources=sources,
            retrieval_metadata={
                "strategy": strategy,
                "chunks_retrieved": len(chunks),
                "latency_ms": {
                    "retrieval": retrieval_latency_ms,
                    "llm_inference": llm_latency_ms,
                    "total": total_latency_ms,
                },
            },
        )


rag_pipeline = RAGPipeline()
