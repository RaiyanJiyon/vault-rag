# VaultRAG Core

VaultRAG is a privacy-first retrieval-augmented generation app for searching internal documents. It redacts sensitive data before indexing, combines semantic and keyword search, and runs generation through a local Ollama service.

## Features

- PII and sensitive-data redaction before indexing.
- Hybrid retrieval with Qdrant and Elasticsearch.
- Local LLM responses with citations and streaming.
- Cookie-based authentication, role and department access controls, and audit logging.
- React web app for chat, documents, user management, and audit review.

## Requirements

For the full Docker setup, install Docker Engine/Desktop with the Docker Compose v2 plugin. Allow at least 8 GB RAM and 20 GB free disk; Elasticsearch and the language model need extra memory and disk space. The first build downloads container images, Python packages, the spaCy model, and an Ollama model.

For local development, install Python 3.11, [uv](https://docs.astral.sh/uv/), Node.js, and [pnpm](https://pnpm.io/installation), in addition to Docker Compose for the backing services.

## Quick start: full stack in Docker

Run these commands from the repository root after cloning:

```bash
git clone <repository-url>
cd vault-rag-core
cp .env.example .env
```

Edit `.env` and set a strong URL-safe `POSTGRES_PASSWORD` (for example, generate one with `openssl rand -hex 24`), update the password portion of `DATABASE_URL` to match, and replace `JWT_SECRET_KEY` with a random value of at least 32 bytes (for example, `openssl rand -hex 32`). Keep `.env` private and never commit it. The example `DATABASE_URL` targets localhost for local development; Compose overrides it inside the app containers.

Build and start all services:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml --profile fullstack up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml ps
```

Wait for PostgreSQL, Qdrant, Elasticsearch, and Ollama to become healthy and for the migration container to finish. Download the default model (this can take several minutes):

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec ollama ollama pull llama3.2:3b
```

Create the first admin account. The command prompts for an email and password; it only works while the users table is empty:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec api /app/.venv/bin/python -m app.cli create-admin
```

Open <http://localhost:5173> and sign in with that account. The API docs are at <http://localhost:8001/docs>. Check `http://localhost:8001/health` for API liveness and `http://localhost:8001/ready` for database/search service readiness. Readiness does not check that the Ollama model has been pulled.

Stop the stack and keep its data with:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml down
```

To erase all stored databases, documents, and downloaded models, use `down -v` instead. This permanently deletes the Compose volumes.

## Local development

First prepare `.env` as above. Its local-development URLs should point at `localhost` (as in `.env.example`). Start PostgreSQL, Qdrant, Elasticsearch, and Ollama in Docker from the repository root:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d postgres qdrant elasticsearch ollama
docker compose --env-file .env -f deploy/docker-compose.yml exec ollama ollama pull llama3.2:3b
```

In terminal one, install backend dependencies, apply migrations, create the first admin, and start the API:

```bash
cd backend
uv sync --locked
uv run alembic upgrade head
uv run python -m app.cli create-admin
uv run uvicorn app.main:app --reload --port 8001
```

In terminal two, install frontend dependencies and start Vite:

```bash
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

Open <http://localhost:5173>. The Vite proxy sends `/api/v1` requests to `http://127.0.0.1:8001`; if you change the API address, update `frontend/vite.config.ts` too.

## Tests and quality checks

Run backend commands from `backend/`:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests evals
uv run pytest tests/
uv run python -m evals.run_eval --strict
```

Run frontend commands from `frontend/`:

```bash
pnpm test
pnpm lint
pnpm format:check
pnpm build
```

## Documentation

- [Backend guide](backend/README.md) and [frontend guide](frontend/README.md)
- [Architecture](docs/architecture.md), [API specification](docs/api-specification.md), and [database design](docs/database-design.md)
- [Deployment guide](docs/deployment.md) and [operational runbook](docs/runbook.md)
- [Changelog](CHANGELOG.md)
