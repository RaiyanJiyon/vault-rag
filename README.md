# VaultRAG Core

A privacy-first, zero-leakage Retrieval-Augmented Generation (RAG) system designed for organizations handling sensitive internal documents.

## Key Features

- **Zero-Leakage PII Redaction**: Automatic entity detection and deterministic `<TYPE_N>` placeholder substitution via Microsoft Presidio + custom high-confidence recognizers before indexing.
- **Hybrid Retrieval & Grounded RAG**: Dual-indexed storage across **Qdrant** (semantic vectors with `all-MiniLM-L6-v2`) and **Elasticsearch 8.14** (BM25 keyword search), merged with Reciprocal Rank Fusion (RRF).
- **Local LLM Streaming**: Real-time Server-Sent Events (SSE) token streaming powered by **Ollama** (`llama3.2:3b`), complete with term-coverage confidence scoring and source citations.
- **Sensitive Query Guardrails**: Strict refusal enforcement for confidential queries (e.g., salary, compensation, medical, and performance records) with zero placeholder leakage.
- **Role-Based Access Control & Audit Trail**: JWT authentication (`admin`, `hr_manager`, `user`), immutable `audit_events` logging, compliance metrics, and OWASP security headers.
- **Enterprise Web UI**: React 19 + TypeScript + Tailwind CSS dark-theme interface for AI Chat, Document Management, User Management, and Compliance Audit Inspection.

## Tech Stack

- **Backend**: Python 3.11, FastAPI, SQLAlchemy (async), Alembic, Microsoft Presidio, `uv`
- **Data & AI**: PostgreSQL 16, Qdrant v1.16, Elasticsearch 8.14, Ollama (`llama3.2:3b`), Sentence-Transformers
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, React Router, Vitest + React Testing Library
- **Infrastructure**: Docker Compose, Nginx, GitHub Actions CI

## Quick Start

### 1. Environment Setup
```bash
cp .env.example .env
# Update POSTGRES_PASSWORD, DATABASE_URL, and JWT_SECRET_KEY in .env
```

### 2. Option A — Full-Stack Docker Compose
Run the entire stack (PostgreSQL, Qdrant, Elasticsearch, Ollama, FastAPI API, and Nginx Frontend):
```bash
docker compose -f deploy/docker-compose.yml --profile fullstack up -d --build
```
Pull the local LLM inside the Ollama container:
```bash
docker compose -f deploy/docker-compose.yml exec ollama ollama pull llama3.2:3b
```
Access the app at `http://localhost:5173` and API docs at `http://localhost:8001/docs`.

### 2. Option B — Local Development (Backing Services in Docker)
Start only the databases and Ollama:
```bash
docker compose -f deploy/docker-compose.yml up -d
```

Start the backend API (`http://127.0.0.1:8001`):
```bash
cd backend
uv sync --locked
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8001
```

Start the frontend dev server (`http://localhost:5173`):
```bash
cd frontend
pnpm install
pnpm dev
```

## Running Tests & Quality Checks

**Backend:**
```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests
uv run pytest tests/
```

**Frontend:**
```bash
cd frontend
pnpm test
pnpm lint
pnpm format
pnpm build
```

## Project Status

- **Current Version**: `v0.1.0` (All Sprints 0–6 complete)
- **Changelog**: See [CHANGELOG.md](CHANGELOG.md)

## Documentation

See the `docs/` directory for full specifications:
- [Architecture](docs/architecture.md)
- [API Specification](docs/api-specification.md)
- [Database Design](docs/database-design.md)
- [Development Plan](docs/development-plan.md)
- [Operational Runbook](docs/runbook.md)
