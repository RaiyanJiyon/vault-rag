import os
from collections.abc import Iterator

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-pytest-min-32-bytes!!")
os.environ.setdefault("APP_ENV", "test")

from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_dependency_overrides() -> Iterator[None]:
    """Ensure FastAPI dependency overrides never leak across tests."""
    yield
    app.dependency_overrides.clear()
