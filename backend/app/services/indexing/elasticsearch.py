import logging
import uuid
from typing import Any

from elasticsearch import AsyncElasticsearch, NotFoundError
from elasticsearch.helpers import async_bulk

from app.core.config import settings
from app.models.chunk import Chunk

logger = logging.getLogger(__name__)


class ElasticsearchService:
    """Manages Elasticsearch BM25 index lifecycle and chunk indexing."""

    def __init__(
        self,
        url: str = settings.elasticsearch_url,
        index_name: str = settings.elasticsearch_index,
    ) -> None:
        self.url = url
        self.index_name = index_name
        self.client = AsyncElasticsearch(hosts=[self.url])

    async def ensure_index_exists(self) -> None:
        """Create the BM25 chunk index with explicit mappings if it does not exist."""
        try:
            exists = await self.client.indices.exists(index=self.index_name)
            if not exists:
                logger.info("Creating Elasticsearch index '%s'", self.index_name)
                mappings: dict[str, Any] = {
                    "properties": {
                        "chunk_id": {"type": "keyword"},
                        "document_id": {"type": "keyword"},
                        "chunk_index": {"type": "integer"},
                        "text": {"type": "text", "analyzer": "standard"},
                        "page_number": {"type": "integer"},
                        "section": {"type": "keyword"},
                        "token_count": {"type": "integer"},
                    }
                }
                await self.client.indices.create(
                    index=self.index_name,
                    mappings=mappings,
                )
        except Exception as err:
            body = getattr(err, "body", None)
            logger.error("Failed to ensure Elasticsearch index exists: %s (body: %s)", err, body)
            raise

    async def index_chunks(self, chunks: list[Chunk]) -> None:
        """
        Bulk index redacted chunks into Elasticsearch for BM25 keyword search.
        Guaranteed to only receive and index redacted chunk text.
        """
        if not chunks:
            return
        await self.ensure_index_exists()
        actions = [
            {
                "_index": self.index_name,
                "_id": str(chunk.id),
                "_source": {
                    "chunk_id": str(chunk.id),
                    "document_id": str(chunk.document_id),
                    "chunk_index": chunk.chunk_index,
                    "text": chunk.text_redacted,  # Guaranteed redacted
                    "page_number": chunk.page_number,
                    "section": chunk.section,
                    "token_count": chunk.token_count,
                },
            }
            for chunk in chunks
        ]
        try:
            success_count, _ = await async_bulk(self.client, actions)
            logger.info(
                "Indexed %d chunks into Elasticsearch index '%s'",
                success_count,
                self.index_name,
            )
        except Exception as err:
            body = getattr(err, "body", None)
            logger.error("Failed to bulk index chunks in Elasticsearch: %s (body: %s)", err, body)
            raise

    async def delete_document_chunks(self, document_id: uuid.UUID) -> None:
        """Delete all indexed chunks for a given document via delete_by_query."""
        try:
            await self.client.delete_by_query(
                index=self.index_name,
                query={"term": {"document_id": str(document_id)}},
                conflicts="proceed",
            )
            logger.info("Deleted Elasticsearch chunks for document %s", document_id)
        except NotFoundError:
            logger.debug(
                "Elasticsearch index '%s' does not exist; skipping deletion",
                self.index_name,
            )

    async def search(
        self,
        query_text: str,
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Search Elasticsearch BM25 index matching query terms in the text field.
        Returns document dict with BM25 score.
        """
        await self.ensure_index_exists()

        response = await self.client.search(
            index=self.index_name,
            query={"match": {"text": query_text}},
            size=top_k,
        )

        hits = response.get("hits", {}).get("hits", [])
        scored_results: list[dict[str, Any]] = []
        for hit in hits:
            source = hit.get("_source", {})
            scored_results.append(
                {
                    "chunk_id": str(source.get("chunk_id", hit.get("_id"))),
                    "document_id": str(source.get("document_id", "")),
                    "chunk_index": source.get("chunk_index", 0),
                    "text": source.get("text", ""),
                    "page_number": source.get("page_number"),
                    "section": source.get("section"),
                    "score": float(hit.get("_score") or 0.0),
                }
            )

        return scored_results


elasticsearch_service = ElasticsearchService()
