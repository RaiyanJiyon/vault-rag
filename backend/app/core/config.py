from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "VaultRAG"
    app_version: str = "0.1.0"
    app_env: str = "development"
    log_level: str = "INFO"

    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    database_url: str

    jwt_secret_key: SecretStr
    jwt_algorithm: str = "HS256"

    redaction_confidence_threshold: float = 0.80

    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_collection: str = "vaultrag_chunks"

    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_dim: int = 384

    elasticsearch_url: str = "http://localhost:9200"
    elasticsearch_index: str = "vaultrag_chunks"

    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_timeout_seconds: float = 180.0

    max_file_size_bytes: int = 52_428_800

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()  # type: ignore[call-arg]
