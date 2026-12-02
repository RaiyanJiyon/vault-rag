# VaultRAG Core

A privacy-first, zero-leakage Retrieval-Augmented Generation (RAG) system designed for organizations handling sensitive internal documents.

## Key Features

- **Zero-Leakage PII Redaction**: Automatic entity detection and deterministic `<TYPE_N>` placeholder substitution via Microsoft Presidio + custom high-confidence recognizers (salary, SSN, international phone, medical, bank/routing, internal corporate email) applied before chunking.
- **Hybrid Retrieval & Grounded RAG**: Dual-indexed storage across **Qdrant** (semantic vectors with `all-MiniLM-L6-v2`) and **Elasticsearch 8.14** (BM25 keyword search), merged with Reciprocal Rank Fusion (RRF) and nonce-delimited prompt isolation.
- **Local LLM Streaming**: Real-time Server-Sent Events (SSE) token streaming powered by **Ollama** (`llama3.2:3b`), complete with exact-token confidence scoring and source citations.
- **Sensitive Query & Output Guardrails**: Unicode-normalized refusal enforcement for confidential queries (salary, compensation, medical, and performance records) plus post-generation leak scanning.
- **Role-Based Access Control, Cookies & Audit Trail**: Short-lived `HttpOnly` cookie JWT auth with refresh rotation, Double-Submit CSRF protection, Argon2id password hashing, department-level document isolation (`admin`, `hr_manager`, `user`), immutable PostgreSQL `audit_events` logging, sliding-window rate limiting, and OWASP security headers.
- **Observability & Evaluation**: Structured `structlog` JSON logging with `X-Request-ID`, dependency-verified `/ready`, Prometheus `/metrics`, and an offline security/retrieval evaluation harness (`evals/run_eval.py`).
- **Enterprise Web UI**: React 19 + strict TypeScript + Tailwind CSS dark-theme interface for AI Chat, Document Management, User Management, and Compliance Audit Inspection.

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

## Running Tests, Security Evals & Quality Checks

**Backend:**
```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests evals
uv run pytest tests/
uv run python -m evals.run_eval --strict
```

**Frontend:**
```bash
cd frontend
pnpm test
pnpm lint
pnpm format:check
pnpm build
```

## Offline Evaluation Benchmark

Run `uv run python -m evals.run_eval --strict` inside `backend/` to execute the deterministic benchmark across Presidio PII redaction, adversarial obfuscated guardrail probes, and department-isolated RRF retrieval:

| Metric | Target | Measured Benchmark |
|---|---|---|
| PII Redaction Leakage Rate | `0.0%` | `0.0%` (`0/4` multi-entity cases) |
| Input Guardrail Accuracy | `100%` | `100.0%` (`12/12` adversarial & safe queries) |
| Output Leak Guard Accuracy | `100%` | `3/3` |
| Hybrid Retrieval Recall@3 / MRR | `1.00` | `1.00` / `1.00` |
| RBAC Cross-Department Violations | `0` | `0` |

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
