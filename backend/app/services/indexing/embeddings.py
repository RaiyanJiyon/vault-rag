import threading

from sentence_transformers import SentenceTransformer

from app.core.config import settings


class EmbeddingService:
    """Generates local vector embeddings using sentence-transformers (all-MiniLM-L6-v2)."""

    def __init__(self, model_name: str = settings.embedding_model) -> None:
        self.model_name = model_name
        self._model: SentenceTransformer | None = None
        self._load_lock = threading.Lock()

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            with self._load_lock:
                if self._model is None:
                    loaded = SentenceTransformer(self.model_name)
                    dim = loaded.get_sentence_embedding_dimension()
                    if dim is not None and dim != settings.embedding_dim:
                        raise ValueError(f"Embedding dimension mismatch: model={dim}, config={settings.embedding_dim}")
                    self._model = loaded
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate dense vector embeddings for a list of strings."""
        if not texts:
            return []
        embeddings = self.model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return embeddings.tolist()

    def embed_query(self, query: str) -> list[float]:
        """Generate vector embedding for a single non-empty search query string."""
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Cannot embed an empty query")
        return self.embed_texts([cleaned])[0]


embedding_service = EmbeddingService()
