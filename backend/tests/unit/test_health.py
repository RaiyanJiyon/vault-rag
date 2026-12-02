import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_readiness_endpoint_healthy(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _ok() -> str:
        return "ok"

    monkeypatch.setattr(main_module, "_check_postgres", _ok)
    monkeypatch.setattr(main_module, "_check_qdrant", _ok)
    monkeypatch.setattr(main_module, "_check_elasticsearch", _ok)

    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"postgres": "ok", "qdrant": "ok", "elasticsearch": "ok"},
    }


def test_readiness_endpoint_degraded(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _ok() -> str:
        return "ok"

    async def _unavailable() -> str:
        return "unavailable"

    monkeypatch.setattr(main_module, "_check_postgres", _ok)
    monkeypatch.setattr(main_module, "_check_qdrant", _unavailable)
    monkeypatch.setattr(main_module, "_check_elasticsearch", _ok)

    response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "checks": {"postgres": "ok", "qdrant": "unavailable", "elasticsearch": "ok"},
    }


def test_api_routes_include_no_store_cache_header() -> None:
    response = client.get("/api/v1/documents")
    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"
