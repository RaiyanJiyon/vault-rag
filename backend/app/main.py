from fastapi import FastAPI

from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Secure Retrieval-Augmented Generation System",
)


@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    """Check whether the API process is running."""
    return {
        "status": "healthy",
        "service": settings.app_name,
    }


@app.get("/ready", tags=["Health"])
async def readiness_check() -> dict[str, str]:
    """Check application readiness."""
    return {
        "status": "ready",
    }
