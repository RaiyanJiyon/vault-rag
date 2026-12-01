from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

# Create the asynchronous database engine.
engine = create_async_engine(
    settings.database_url.get_secret_value(),
    echo=settings.app_env == "development",
    pool_pre_ping=True,
)

# Create a factory for database sessions.
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


# Dependency used by FastAPI endpoints.
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


# Gracefully close database connections.
async def close_db() -> None:
    await engine.dispose()
