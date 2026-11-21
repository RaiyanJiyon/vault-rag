from sentence_transformers import SentenceTransformer

from app.core.config import settings


class EmbeddingService:
    """Generates local vector embeddings using sentence-transformers (all-MiniLM-L6-v2)."""

    def __init__(self, model_name: str = settings.embedding_model) -> None:
        self.model_name = model_name
        self._model: SentenceTransformer | None = None

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate dense vector embeddings for a list of strings."""
        if not texts:
            return []
        embeddings = self.model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
        return embeddings.tolist()

    def embed_query(self, query: str) -> list[float]:
        """Generate vector embedding for a single search query string."""
        return self.embed_texts([query])[0]


embedding_service = EmbeddingService()
