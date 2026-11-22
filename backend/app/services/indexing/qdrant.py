import logging
import uuid
from typing import Any

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import settings
from app.models.chunk import Chunk

logger = logging.getLogger(__name__)


class QdrantService:
    """Manages vector collection lifecycle and point upserts in Qdrant."""

    def __init__(
        self,
        host: str = settings.qdrant_host,
        port: int = settings.qdrant_port,
        collection_name: str = settings.qdrant_collection,
        vector_dim: int = settings.embedding_dim,
    ) -> None:
        self.host = host
        self.port = port
        self.collection_name = collection_name
        self.vector_dim = vector_dim
        self.client = AsyncQdrantClient(host=self.host, port=self.port, check_compatibility=False)

    async def ensure_collection_exists(self) -> None:
        """Create the Qdrant collection if it does not already exist."""
        collections = await self.client.get_collections()
        existing_names = [c.name for c in collections.collections]

        if self.collection_name not in existing_names:
            logger.info("Creating Qdrant collection '%s' (dim: %d)", self.collection_name, self.vector_dim)
            await self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=qmodels.VectorParams(
                    size=self.vector_dim,
                    distance=qmodels.Distance.COSINE,
                ),
            )

    async def upsert_chunks(
        self,
        chunks: list[Chunk],
        vectors: list[list[float]],
    ) -> None:
        """
        Upsert chunk vector embeddings and metadata payloads into Qdrant.
        Only redacted text is stored in the payload.
        """
        if not chunks:
            return

        await self.ensure_collection_exists()

        points: list[qmodels.PointStruct] = []
        for chunk, vector in zip(chunks, vectors, strict=True):
            point_id = str(chunk.id)
            payload: dict[str, Any] = {
                "chunk_id": point_id,
                "document_id": str(chunk.document_id),
                "chunk_index": chunk.chunk_index,
                "text": chunk.text_redacted,  # Guaranteed redacted
                "page_number": chunk.page_number,
                "section": chunk.section,
                "token_count": chunk.token_count,
            }

            points.append(
                qmodels.PointStruct(
                    id=point_id,
                    vector=vector,
                    payload=payload,
                )
            )

        await self.client.upsert(
            collection_name=self.collection_name,
            points=points,
        )
        logger.info("Upserted %d vector points into Qdrant collection '%s'", len(points), self.collection_name)

    async def delete_document_chunks(self, document_id: uuid.UUID) -> None:
        """Remove all vector points belonging to a specific document."""
        await self.client.delete(
            collection_name=self.collection_name,
            points_selector=qmodels.FilterSelector(
                filter=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="document_id",
                            match=qmodels.MatchValue(value=str(document_id)),
                        )
                    ]
                )
            ),
        )

    async def search(
        self,
        query_vector: list[float],
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Search Qdrant for the top_k nearest chunk vectors using cosine similarity.
        Returns payload dict with relevance score.
        """
        await self.ensure_collection_exists()

        response = await self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            limit=top_k,
            with_payload=True,
        )

        scored_results: list[dict[str, Any]] = []
        for scored_point in response.points:
            payload = scored_point.payload or {}
            scored_results.append(
                {
                    "chunk_id": str(payload.get("chunk_id", scored_point.id)),
                    "document_id": str(payload.get("document_id", "")),
                    "chunk_index": payload.get("chunk_index", 0),
                    "text": payload.get("text", ""),
                    "page_number": payload.get("page_number"),
                    "section": payload.get("section"),
                    "score": float(scored_point.score),
                }
            )

        return scored_results


qdrant_service = QdrantService()
