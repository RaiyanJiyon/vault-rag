from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _resolve_env_file() -> Path | None:
    repo_env = Path(__file__).resolve().parents[3] / ".env"
    if repo_env.is_file():
        return repo_env
    cwd_env = Path(".env")
    if cwd_env.is_file():
        return cwd_env
    return None


class Settings(BaseSettings):
    app_name: str = "VaultRAG"
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    log_level: str = "INFO"

    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    database_url: SecretStr

    jwt_secret_key: SecretStr
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_issuer: str = "vaultrag"
    jwt_audience: str = "vaultrag-api"
    access_token_expire_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=30)

    # Cookie & CSRF configuration
    access_cookie_name: str = "vaultrag_access_token"
    refresh_cookie_name: str = "vaultrag_refresh_token"
    csrf_cookie_name: str = "vaultrag_csrf_token"
    csrf_header_name: str = "X-CSRF-Token"
    cookie_secure: bool | None = None
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    redaction_confidence_threshold: float = Field(default=0.80, ge=0.0, le=1.0)

    qdrant_host: str = "localhost"
    qdrant_port: int = Field(default=6333, ge=1, le=65535)
    qdrant_collection: str = "vaultrag_chunks"
    qdrant_min_score: float = Field(default=0.20, ge=0.0, le=1.0)

    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_dim: int = Field(default=384, gt=0)

    elasticsearch_url: str = "http://localhost:9200"
    elasticsearch_index: str = "vaultrag_chunks"

    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_timeout_seconds: float = Field(default=180.0, gt=0.0)

    max_file_size_bytes: int = Field(default=52_428_800, gt=0)
    upload_dir: Path = Path("uploads")

    model_config = SettingsConfigDict(
        env_file=_resolve_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def use_secure_cookies(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.is_production

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, v: SecretStr) -> SecretStr:
        secret = v.get_secret_value()
        if len(secret.encode("utf-8")) < 32:
            raise ValueError("jwt_secret_key must be at least 32 bytes for HS256/HS384/HS512")
        if "REPLACE_WITH" in secret or secret in {"secret", "changeme"}:
            raise ValueError("jwt_secret_key must not use a placeholder value")
        return v

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        if "*" in self.allowed_origins:
            raise ValueError("Wildcard '*' is not allowed in allowed_origins")
        if self.cookie_samesite == "none" and not self.use_secure_cookies:
            raise ValueError("cookie_samesite='none' requires secure cookies")
        return self


settings = Settings()  # type: ignore[call-arg]
