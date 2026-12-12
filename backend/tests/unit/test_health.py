import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "version" in data
    assert "timestamp" in data
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_rfc7807_problem_details_on_http_and_validation_errors() -> None:
    unauth = client.get("/api/v1/documents")
    assert unauth.status_code == 401
    assert unauth.headers["content-type"].startswith("application/problem+json")
    body = unauth.json()
    assert body["status"] == 401
    assert body["instance"] == "/api/v1/documents"
    assert "trace_id" in body
    assert "detail" in body

    invalid = client.post("/api/v1/auth/login", json={"email": "not-an-email", "password": ""})
    assert invalid.status_code == 422
    assert invalid.headers["content-type"].startswith("application/problem+json")
    assert invalid.json()["type"].endswith("/validation-error")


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
    response = client.get("/api/v1/documents", headers={"X-Request-ID": "req-test-123"})
    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"] == "req-test-123"


def test_prometheus_metrics_endpoint() -> None:
    client.get("/health")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    assert "# TYPE vaultrag_http_requests_total counter" in body
    assert 'vaultrag_http_requests_total{method="GET",path="/health",status="200"}' in body
    assert "# TYPE vaultrag_http_request_duration_seconds histogram" in body
    assert "# TYPE vaultrag_rag_queries_total counter" in body
    assert "# TYPE vaultrag_pii_redactions_total counter" in body
