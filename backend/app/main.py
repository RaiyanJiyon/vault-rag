import asyncio
import hmac
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1.admin import router as admin_router
from app.api.v1.documents import router as documents_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.query import router as query_router
from app.core.config import settings
from app.core.database import AsyncSessionLocal, close_db
from app.services.indexing import elasticsearch_service, qdrant_service
from app.services.rag import ollama_service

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


@app.middleware("http")
async def csrf_and_security_headers(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Enforce CSRF double-submit verification for cookie-authenticated mutations and attach OWASP headers."""
    if request.method.upper() not in SAFE_HTTP_METHODS and request.url.path.startswith("/api/"):
        has_auth_cookie = bool(request.cookies.get(settings.access_cookie_name) or request.cookies.get(settings.refresh_cookie_name))
        if has_auth_cookie and request.url.path not in CSRF_EXEMPT_PATHS:
            origin = request.headers.get("origin")
            if origin and not _is_origin_allowed(origin):
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"detail": "CSRF origin check failed"},
                )

            csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
            csrf_header = request.headers.get(settings.csrf_header_name)
            if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"detail": "CSRF token validation failed"},
                )

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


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


@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    """Check whether the API process is running."""
    return {
        "status": "healthy",
        "service": settings.app_name,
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
