import asyncio
import hmac
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from http import HTTPStatus
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1.admin import router as admin_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.documents import router as documents_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.query import router as query_router
from app.core.config import settings
from app.core.database import AsyncSessionLocal, close_db
from app.core.logging import (
    bind_request_context,
    clear_request_context,
    configure_logging,
    get_logger,
)
from app.core.metrics import metrics
from app.services.indexing import elasticsearch_service, qdrant_service
from app.services.rag import ollama_service

configure_logging(
    settings.log_level,
    json_logs=settings.app_env in {"production", "staging"},
)
logger = get_logger("app.http")

SAFE_HTTP_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
CSRF_EXEMPT_PATHS = frozenset({"/api/v1/auth/login"})


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and clean shutdown of connection pools."""
    yield
    await close_db()
    await qdrant_service.close()
    await elasticsearch_service.close()
    await ollama_service.close()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Secure Retrieval-Augmented Generation System",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", settings.csrf_header_name],
)


def _is_origin_allowed(origin_header: str) -> bool:
    parsed = urlparse(origin_header)
    normalized = f"{parsed.scheme}://{parsed.netloc}".lower()
    allowed = {o.rstrip("/").lower() for o in settings.allowed_origins}
    return normalized in allowed


def _resolve_metric_path(request: Request) -> str:
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    if isinstance(route_path, str):
        return route_path
    if request.url.path in {"/health", "/ready", "/metrics"}:
        return request.url.path
    return "unmatched"


def _problem_response(
    *,
    request: Request,
    status_code: int,
    detail: object,
    slug: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    try:
        title = HTTPStatus(status_code).phrase
    except ValueError:
        title = "Error"
    trace_id = request.headers.get("X-Request-ID") or getattr(request.state, "request_id", None) or str(uuid.uuid4())
    return JSONResponse(
        status_code=status_code,
        media_type="application/problem+json",
        headers=headers,
        content={
            "type": f"https://vaultrag.internal/errors/{slug}",
            "title": title,
            "status": status_code,
            "detail": detail,
            "instance": request.url.path,
            "trace_id": trace_id,
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    slug = f"http-{exc.status_code}"
    return _problem_response(
        request=request,
        status_code=exc.status_code,
        detail=exc.detail,
        slug=slug,
        headers=dict(exc.headers) if exc.headers else None,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return _problem_response(
        request=request,
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=jsonable_encoder(exc.errors()),
        slug="validation-error",
    )


@app.middleware("http")
async def csrf_and_security_headers(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Enforce CSRF double-submit verification, bind structured request context, and attach OWASP/observability headers."""
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    start_time = time.perf_counter()
    bind_request_context(request_id=request_id, method=request.method, path=request.url.path)

    response: Response | None = None
    try:
        if request.method.upper() not in SAFE_HTTP_METHODS and request.url.path.startswith("/api/"):
            has_auth_cookie = bool(request.cookies.get(settings.access_cookie_name) or request.cookies.get(settings.refresh_cookie_name))
            if has_auth_cookie and request.url.path not in CSRF_EXEMPT_PATHS:
                origin = request.headers.get("origin")
                if origin and not _is_origin_allowed(origin):
                    response = _problem_response(
                        request=request,
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="CSRF origin check failed",
                        slug="csrf-origin-failed",
                    )

                if response is None:
                    csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
                    csrf_header = request.headers.get(settings.csrf_header_name)
                    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
                        response = _problem_response(
                            request=request,
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="CSRF token validation failed",
                            slug="csrf-token-failed",
                        )

        if response is None:
            response = await call_next(request)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"

        elapsed = time.perf_counter() - start_time
        metric_path = _resolve_metric_path(request)
        metrics.http_requests_total.inc(method=request.method, path=metric_path, status=str(response.status_code))
        metrics.http_request_duration_seconds.observe(elapsed, method=request.method, path=metric_path)

        if request.url.path not in {"/health", "/metrics"}:
            logger.info(
                "http_request_completed",
                status_code=response.status_code,
                duration_ms=round(elapsed * 1000, 2),
            )
        return response
    finally:
        clear_request_context()


# API v1 routes
app.include_router(
    auth_router,
    prefix="/api/v1/auth",
    tags=["Authentication"],
)
app.include_router(
    documents_router,
    prefix="/api/v1/documents",
    tags=["Documents"],
)
app.include_router(
    admin_router,
    prefix="/api/v1/admin",
    tags=["Admin"],
)
app.include_router(
    query_router,
    prefix="/api/v1/query",
    tags=["Query"],
)
app.include_router(
    conversations_router,
    prefix="/api/v1/conversations",
    tags=["Conversations"],
)


@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    """Check whether the API process is running."""
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
        "timestamp": datetime.now(UTC).isoformat(),
    }


async def _check_postgres() -> str:
    try:
        async with asyncio.timeout(2.0):
            async with AsyncSessionLocal() as session:
                await session.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        return "unavailable"


async def _check_qdrant() -> str:
    try:
        async with asyncio.timeout(2.0):
            await qdrant_service.client.get_collections()
        return "ok"
    except Exception:
        return "unavailable"


async def _check_elasticsearch() -> str:
    try:
        async with asyncio.timeout(2.0):
            ok = await elasticsearch_service.client.ping()
        return "ok" if ok else "unavailable"
    except Exception:
        return "unavailable"


@app.get("/ready", tags=["Health"])
async def readiness_check() -> JSONResponse:
    """Verify PostgreSQL, Qdrant, and Elasticsearch connectivity before accepting traffic."""
    pg_status, qdrant_status, es_status = await asyncio.gather(
        _check_postgres(),
        _check_qdrant(),
        _check_elasticsearch(),
    )
    checks = {
        "postgres": pg_status,
        "qdrant": qdrant_status,
        "elasticsearch": es_status,
    }
    all_ok = all(v == "ok" for v in checks.values())
    return JSONResponse(
        status_code=status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "status": "ready" if all_ok else "degraded",
            "checks": checks,
        },
    )


@app.get("/metrics", tags=["Observability"], include_in_schema=False)
async def prometheus_metrics() -> Response:
    """Expose Prometheus-compatible text metrics for monitoring scrapers."""
    return Response(
        content=metrics.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
