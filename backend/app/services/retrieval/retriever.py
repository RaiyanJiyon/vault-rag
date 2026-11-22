from dataclasses import dataclass
from typing import Any, Literal

from app.services.indexing.elasticsearch import (
    ElasticsearchService,
    elasticsearch_service,
)
from app.services.indexing.embeddings import (
    EmbeddingService,
    embedding_service,
)
from app.services.indexing.qdrant import QdrantService, qdrant_service

RetrievalStrategy = Literal["semantic", "keyword", "hybrid"]


@dataclass(slots=True)
class RetrievedChunk:
    chunk_id: str
    document_id: str
    chunk_index: int
    text: str
    score: float
    page_number: int | None = None
    section: str | None = None


class RetrieverService:
    """Orchestrates semantic, keyword, and hybrid (RRF) retrieval strategies."""

    def __init__(
        self,
        qdrant: QdrantService = qdrant_service,
        es: ElasticsearchService = elasticsearch_service,
        embedder: EmbeddingService = embedding_service,
    ) -> None:
        self.qdrant = qdrant
        self.es = es
        self.embedder = embedder

    async def retrieve_semantic(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        """Perform semantic search using dense embeddings and cosine similarity in Qdrant."""
        vectors = self.embedder.embed_texts([query])
        results = await self.qdrant.search(query_vector=vectors[0], top_k=top_k)
        return [
            RetrievedChunk(
                chunk_id=r["chunk_id"],
                document_id=r["document_id"],
                chunk_index=r["chunk_index"],
                text=r["text"],
                page_number=r.get("page_number"),
                section=r.get("section"),
                score=r["score"],
            )
            for r in results
        ]

    async def retrieve_keyword(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        """Perform sparse keyword search using BM25 in Elasticsearch."""
        results = await self.es.search(query_text=query, top_k=top_k)
        return [
            RetrievedChunk(
                chunk_id=r["chunk_id"],
                document_id=r["document_id"],
                chunk_index=r["chunk_index"],
                text=r["text"],
                page_number=r.get("page_number"),
                section=r.get("section"),
                score=r["score"],
            )
            for r in results
        ]

    async def retrieve_hybrid(
        self,
        query: str,
        top_k: int = 5,
        rrf_k: int = 60,
    ) -> list[RetrievedChunk]:
        """
        Perform hybrid retrieval combining Qdrant semantic search and Elasticsearch BM25
        using Reciprocal Rank Fusion (RRF):
            RRF_score(d) = sum_{m in M} (1 / (rrf_k + rank_m(d)))
        """
        # Fetch up to top_k * 2 candidates from each source to maximize candidate recall
        candidate_limit = max(top_k * 2, 10)
        semantic_results = await self.retrieve_semantic(query=query, top_k=candidate_limit)
        keyword_results = await self.retrieve_keyword(query=query, top_k=candidate_limit)

        chunk_pool: dict[str, dict[str, Any]] = {}
        rrf_scores: dict[str, float] = {}

        # 1. Rank semantic results (1-based rank)
        for rank, chunk in enumerate(semantic_results, start=1):
            cid = chunk.chunk_id
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (rrf_k + rank))
            if cid not in chunk_pool:
                chunk_pool[cid] = {
                    "document_id": chunk.document_id,
                    "chunk_index": chunk.chunk_index,
                    "text": chunk.text,
                    "page_number": chunk.page_number,
                    "section": chunk.section,
                }

        # 2. Rank keyword results (1-based rank)
        for rank, chunk in enumerate(keyword_results, start=1):
            cid = chunk.chunk_id
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (rrf_k + rank))
            if cid not in chunk_pool:
                chunk_pool[cid] = {
                    "document_id": chunk.document_id,
                    "chunk_index": chunk.chunk_index,
                    "text": chunk.text,
                    "page_number": chunk.page_number,
                    "section": chunk.section,
                }

        # 3. Sort by aggregated RRF score descending
        sorted_chunk_ids = sorted(
            rrf_scores.keys(),
            key=lambda cid: rrf_scores[cid],
            reverse=True,
        )

        return [
            RetrievedChunk(
                chunk_id=cid,
                document_id=chunk_pool[cid]["document_id"],
                chunk_index=chunk_pool[cid]["chunk_index"],
                text=chunk_pool[cid]["text"],
                page_number=chunk_pool[cid]["page_number"],
                section=chunk_pool[cid]["section"],
                score=round(rrf_scores[cid], 5),
            )
            for cid in sorted_chunk_ids[:top_k]
        ]


retriever_service = RetrieverService()
