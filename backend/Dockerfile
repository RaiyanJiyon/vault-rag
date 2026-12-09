FROM python:3.11-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.6.14 /uv /bin/

WORKDIR /app

# Install locked production dependencies (including pinned en-core-web-lg spaCy model)
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache

FROM python:3.11-slim AS runtime

WORKDIR /app

# Bust CI layer cache on this stage so Debian security patches are never skipped
ARG CACHE_BUST=1

# Apply Debian security patches (e.g., libc6, libzstd1) and remove unused base-image pip/setuptools/wheel
RUN apt-get update \
    && apt-get dist-upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
              /usr/local/lib/python3.11/site-packages/pip* \
              /usr/local/lib/python3.11/site-packages/setuptools* \
              /usr/local/lib/python3.11/site-packages/wheel* \
              /usr/local/bin/pip* \
    && useradd -m -u 1000 vaultrag \
    && mkdir -p /app/uploads \
    && chown vaultrag:vaultrag /app/uploads

COPY --from=builder /app/.venv /app/.venv
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./

USER vaultrag

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["/app/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health').read()"]

CMD ["/app/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
