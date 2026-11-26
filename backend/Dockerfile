FROM python:3.11-slim AS base

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Install system dependencies for building/PDF/healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# Copy application code & migrations
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./

# Create non-root user and uploads directory
RUN useradd -m -u 1000 vaultrag \
    && mkdir -p /app/uploads \
    && chown -R vaultrag:vaultrag /app

USER vaultrag

EXPOSE 8001

CMD ["uv", "run", "--no-sync", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
