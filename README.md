# VaultRAG Core

A privacy-first, zero-leakage **Retrieval-Augmented Generation (RAG)** platform for searching sensitive internal enterprise documents. VaultRAG detects and redacts PII before chunking or indexing, enforces department-level RBAC across relational, vector, and keyword stores, and streams grounded answers via a local **Ollama** LLM.

[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](backend/pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-Async-009688?logo=fastapi&logoColor=white)](backend/app/main.py)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](frontend/package.json)
[![TypeScript Strict](https://img.shields.io/badge/TypeScript-Strict-3178C6?logo=typescript&logoColor=white)](frontend/tsconfig.app.json)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](deploy/docker-compose.yml)
[![Qdrant](https://img.shields.io/badge/Qdrant-v1.16-DC244C)](deploy/docker-compose.yml)
[![Elasticsearch 8.14](https://img.shields.io/badge/Elasticsearch-8.14-005571?logo=elasticsearch&logoColor=white)](deploy/docker-compose.yml)

---

## Table of Contents

- [Key Features](#key-features)
- [Tech Stack](#tech-stack)
- [Architecture & Project Structure](#architecture--project-structure)
- [Prerequisites](#prerequisites)
- [Quick Start with Docker (Recommended)](#quick-start-with-docker-recommended)
- [Creating Admin & User Accounts](#creating-admin--user-accounts)
- [Local Development Setup](#local-development-setup)
- [Testing, Quality Checks & Benchmark](#testing-quality-checks--benchmark)
- [Contributing](#contributing)
- [Documentation](#documentation)

---

## Key Features

### Privacy & Zero-PII-by-Design Ingestion
- **Pre-Chunking PII Redaction**: Extracts text from `.pdf`, `.docx`, and `.txt` files and runs **Microsoft Presidio** + custom high-confidence recognizers (`SALARY`, `US_SSN`, E.164 `PHONE_NUMBER`, `MEDICAL_RECORD`, `ACCOUNT_NUMBER`, `PERFORMANCE_RATING`, and `EnterpriseEmailRecognizer` for `.internal`/corporate domains) across both body segments and section headers before chunking.
- **Overlap Resolution & Placeholder Continuity**: Resolves overlapping entity spans deterministically and maps entities per document (`<PERSON_1>`, `<EMAIL_1>`, `<SALARY_1>`) without storing raw PII in PostgreSQL, Qdrant, or Elasticsearch.
- **Upload Hardening**: Enforces extension checks, magic-byte validation, DOCX zip-bomb limits, bounded streaming disk writes to UUID filenames, and automatic raw upload deletion after indexing.

### Hybrid RAG, Guardrails & Streaming
- **Concurrent Hybrid Search**: Queries **Qdrant** (cosine similarity with `all-MiniLM-L6-v2`) and **Elasticsearch 8.14** (BM25 keyword search) concurrently via **Reciprocal Rank Fusion (RRF, `k=60`)**, with graceful single-backend fallback.
- **Prompt Injection Defense**: Communicates with Ollama's role-separated `/api/chat` API (`system` vs `user`), wraps retrieved context in per-request nonce XML delimiters, and enforces a prompt token budget so system instructions are never truncated.
- **Input & Output Guardrails**: Unicode-normalized (`NFKC`, zero-width stripping) sensitive-query detection plus post-generation output scanning and exact-token confidence scoring.
- **Real-Time SSE Streaming**: Streams tokens live to the React UI with `AbortController` cancellation, expandable document citations, and zero-PII refusal banners.

### Authentication, Department RBAC & Compliance
- **Cookie + CSRF Auth**: `Argon2id` password hashing (`argon2-cffi`), short-lived `PyJWT` access tokens (`15m`), and rotating `HttpOnly` refresh cookies (`7d`) with server-side `jti` revocation — zero JWTs in `localStorage`. Protected against CSRF via Double-Submit tokens (`vaultrag_csrf_token` + `X-CSRF-Token`) and `Origin` checks.
- **Department-Level Access Control**: Enforces `tags["department"]` isolation consistently across PostgreSQL, Qdrant, and Elasticsearch for `admin`, `hr_manager` (`HR`, `General`, `Engineering`, `Operations`), and `user` (`General`, `Engineering`, `Operations`).
- **Immutable Audit Trail & Rate Limiting**: PostgreSQL `audit_events` protected by an append-only database trigger (`trg_audit_events_immutable`), sliding-window rate limiters on login/query/upload endpoints, admin compliance metrics, and OWASP + CSP headers.

### Observability & Enterprise UI
- **Production Telemetry**: `structlog` JSON request logging with `X-Request-ID`, dependency-verified `GET /ready` (PostgreSQL, Qdrant, Elasticsearch), and Prometheus text exposition at `GET /metrics`.
- **Strict React 19 UI**: Dedicated workspace views for AI Chat, Document Management, Admin User Management, and Compliance Audit Inspection, protected by a root `ErrorBoundary`.

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Backend API** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, Async SQLAlchemy 2.0, Alembic, `uv` |
| **Security & Auth** | `PyJWT`, `argon2-cffi` (Argon2id), `HttpOnly` Cookies, Double-Submit CSRF, Sliding-Window Rate Limiter |
| **AI, NLP & Search** | Microsoft Presidio (`en_core_web_lg`), Sentence-Transformers (`all-MiniLM-L6-v2`), Ollama (`llama3.2:3b`), Qdrant v1.16, Elasticsearch 8.14 |
| **Database** | PostgreSQL 16 (`asyncpg`, `JSONB`, `INET`, partial/composite indexes, immutability triggers) |
| **Frontend** | React 19, TypeScript (`strict: true`), Vite 8, Tailwind CSS, React Router, Lucide Icons, Nginx |
| **Observability & QA** | `structlog`, Prometheus `/metrics`, Ruff (`S` Bandit rules), `mypy`, `pytest` + `pytest-cov`, Vitest + React Testing Library, GitHub Actions (`gitleaks`, `pip-audit`, `pnpm audit`, Trivy) |

---

## Architecture & Project Structure

```text
vault-rag-core/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # FastAPI routes (auth, documents, query/SSE, admin)
│   │   ├── core/            # Config, DB, security, CSRF/RBAC permissions, rate limits, logging, metrics
│   │   ├── models/          # SQLAlchemy 2.0 ORM models & constraints
│   │   ├── schemas/         # Pydantic v2 request/response contracts
│   │   ├── services/        # Extractors, Presidio redaction, chunking, Qdrant/ES indexing, RAG & guardrails
│   │   ├── cli.py           # Initial admin bootstrap CLI (`python -m app.cli create-admin`)
│   │   └── main.py          # App lifespan, CSRF/security/observability middleware, /health, /ready, /metrics
│   ├── evals/               # Deterministic offline PII, guardrail, and RRF retrieval evaluation harness
│   ├── migrations/          # Alembic database migrations
│   └── tests/               # 134 unit & pipeline tests (88%+ coverage)
├── frontend/
│   ├── src/                 # React 19 SPA (Chat, Documents, AdminUsers, AuditTrail, AuthContext, ErrorBoundary)
│   ├── Dockerfile           # Unprivileged Nginx container
│   └── nginx.conf           # Reverse proxy (/api/v1 -> api:8000), SSE anti-buffering, OWASP & CSP headers
├── deploy/
│   └── docker-compose.yml   # Full-stack & backing-services Compose definitions
├── docs/                    # Architecture, API spec, DB design, deployment, runbook, testing strategy
├── .github/workflows/ci.yml # Backend, Postgres migration, Frontend, and Security CI pipelines
└── .env.example             # Root environment variable template
```

**Data Flow**:
1. **Ingest**: Admin uploads file → Streaming validation → Text & header extraction → Presidio PII redaction (`<TYPE_N>`) → Chunking → Embedding + Dual-index write (Qdrant + Elasticsearch) → Raw upload purged from disk.
2. **Query**: User submits question → Input guardrail check → Department-filtered hybrid RRF retrieval → Active document verification in PostgreSQL → Role-separated Ollama `/api/chat` stream → Output leak guardrail → Audit event logged.

---

## Prerequisites

- **Docker Compose Setup**: [Docker Engine / Docker Desktop](https://docs.docker.com/get-docker/) with Compose v2 (`docker compose version`), **8 GB+ RAM** (16 GB recommended), and **20 GB+ free disk space** (for Elasticsearch, Docker images, `en_core_web_lg`, and the Ollama model).
- **Local Development Setup** (optional, if running backend/frontend outside Docker):
  - Python 3.11+ and [`uv`](https://docs.astral.sh/uv/)
  - Node.js 22+ and [`pnpm`](https://pnpm.io/installation)

---

## Quick Start with Docker (Recommended)

> **Important:** Run all `docker compose` commands from the **repository root** and always include `--env-file .env -f deploy/docker-compose.yml`.

### 1. Clone the repository

```bash
git clone https://github.com/RaiyanJiyon/vault-rag-core.git
cd vault-rag-core
```

### 2. Create and configure `.env`

```bash
cp .env.example .env
```

Open `.env` and update **three required values**:
1. `POSTGRES_PASSWORD`: set a strong URL-safe password (for example, `openssl rand -hex 24`).
2. `DATABASE_URL`: replace `CHANGE_ME` with the same password (used when running local backend tools/migrations outside Docker; Compose automatically builds internal container `DATABASE_URL`s from `POSTGRES_PASSWORD`).
3. `JWT_SECRET_KEY`: set a random secret of at least 32 bytes (for example, `openssl rand -hex 32`).

```bash
# Quick generator for strong local values:
openssl rand -hex 24   # Use for POSTGRES_PASSWORD
openssl rand -hex 32   # Use for JWT_SECRET_KEY
```

### 3. Build and start the full stack

```bash
docker compose --env-file .env -f deploy/docker-compose.yml --profile fullstack up -d --build
```

Check container status and wait until `postgres`, `qdrant`, `elasticsearch`, and `ollama` report `healthy` and `vaultrag_migrate` exits with code `0` (Elasticsearch can take ~30–60s on first boot):

```bash
docker compose --env-file .env -f deploy/docker-compose.yml --profile fullstack ps
```

### 4. Pull the Ollama language model

Compose does not pre-download LLM weights automatically. Pull the default model (`llama3.2:3b`) once:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec ollama ollama pull llama3.2:3b
```

### 5. Create your first Admin account

VaultRAG has no public sign-up page. Create the initial admin account using the interactive CLI inside the `api` container (see [Creating Admin & User Accounts](#creating-admin--user-accounts) below):

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec api /app/.venv/bin/python -m app.cli create-admin
```

### 6. Access the application

| Interface | URL | Notes |
|---|---|---|
| **Web UI** | <http://localhost:5173> | Sign in with the admin email and password you created |
| **API Docs (Swagger)** | <http://localhost:8000/docs> | Enabled when `APP_ENV=development` (disabled in `production`) |
| **Liveness Check** | <http://localhost:8000/health> | Returns `{"status": "healthy"}` |
| **Readiness Check** | <http://localhost:8000/ready> | Verifies PostgreSQL, Qdrant, and Elasticsearch connectivity |
| **Prometheus Metrics** | <http://localhost:8000/metrics> | Request, RAG latency, PII redaction, and ingestion counters |

### Managing the Docker Stack

```bash
# Stream logs across all services
docker compose --env-file .env -f deploy/docker-compose.yml --profile fullstack logs -f

# Stop containers while preserving databases, indexes, and Ollama models
docker compose --env-file .env -f deploy/docker-compose.yml --profile fullstack down

# Stop containers AND permanently delete all volumes (databases + models)
docker compose --env-file .env -f deploy/docker-compose.yml --profile fullstack down -v
```

---

## Creating Admin & User Accounts

Because VaultRAG is an internal enterprise knowledge system, **public registration is intentionally disabled** (`POST /api/v1/auth/register` does not exist).

### 1. Bootstrap the First Admin Account (Email & Password)

Run the bootstrap CLI (`backend/app/cli.py`). For security, it **only works when the `users` table is completely empty** and prompts interactively for your credentials:

- **In Docker:**
  ```bash
  docker compose --env-file .env -f deploy/docker-compose.yml exec api /app/.venv/bin/python -m app.cli create-admin
  ```
- **In Local Development (inside `backend/`):**
  ```bash
  uv run python -m app.cli create-admin
  ```

Interactive prompts:
```text
Admin email: admin@company.com
Admin password (min. 8 characters): ********
Confirm password: ********
Initial admin created: admin@company.com
```

### 2. Create Team Members (`user`, `hr_manager`, `admin`)

Once signed in as an admin at <http://localhost:5173>:
1. Open **Admin → Users** in the sidebar and click **Create User** to assign an email, password (min. 8 chars), and role.
2. Or call `POST /api/v1/admin/users` using an authenticated admin session (`HttpOnly` cookie + `X-CSRF-Token`).

| Role | Allowed Document Departments | Capabilities |
|---|---|---|
| `admin` | All departments | Upload/delete documents, manage users, inspect audit logs & compliance analytics, query AI chat |
| `hr_manager` | `HR`, `General`, `Engineering`, `Operations` | Browse/query indexed HR & company documents in AI chat |
| `user` | `General`, `Engineering`, `Operations` | Browse/query non-HR indexed documents in AI chat |

---

## Local Development Setup

Use this workflow if you want hot-reloading for FastAPI and Vite while running only PostgreSQL, Qdrant, Elasticsearch, and Ollama in Docker:

1. **Configure `.env`** (ensure `DATABASE_URL` uses `localhost`, matching `.env.example`) and start backing services from the repository root:
   ```bash
   cp .env.example .env
   docker compose --env-file .env -f deploy/docker-compose.yml up -d postgres qdrant elasticsearch ollama
   docker compose --env-file .env -f deploy/docker-compose.yml exec ollama ollama pull llama3.2:3b
   ```

2. **Terminal 1 — Backend API (`http://127.0.0.1:8000`):**
   ```bash
   cd backend
   uv sync --locked
   uv run alembic upgrade head
   uv run python -m app.cli create-admin   # Run once on empty DB
   uv run uvicorn app.main:app --reload --port 8000
   ```

3. **Terminal 2 — Frontend UI (`http://localhost:5173`):**
   ```bash
   cd frontend
   pnpm install --frozen-lockfile
   pnpm dev
   ```

> **Note:** Vite automatically proxies `/api/v1` requests to `http://127.0.0.1:8000` (configured in [frontend/vite.config.ts](frontend/vite.config.ts)).

---

## Testing, Quality Checks & Benchmark

### Backend (`cd backend`)

```bash
uv run ruff check .                      # Lint + Bandit security rules (select = S)
uv run ruff format --check .             # Code formatting check
uv run mypy app tests evals              # Static type checking (78 source files)
uv run pytest tests/                     # Run 134 tests (enforces >= 85% coverage)
uv run python -m evals.run_eval --strict # Deterministic PII, guardrail & retrieval evals
```

### Frontend (`cd frontend`)

```bash
pnpm test                                # Run Vitest + React Testing Library suite (16 tests)
pnpm lint                                # Run ESLint
pnpm format:check                        # Verify Prettier formatting
pnpm build                               # Strict `tsc -b` typecheck + Vite production build
```

### Offline Security & Retrieval Benchmark

Run `uv run python -m evals.run_eval --strict` inside `backend/` to execute the reproducible evaluation suite ([backend/evals/dataset.json](backend/evals/dataset.json)) against Presidio redaction, Unicode-normalized guardrails, and department-isolated RRF retrieval:

| Metric | Target | Measured Benchmark |
|---|---|---|
| PII Redaction Leakage Rate | `0.0%` | `0.0%` (`0/4` multi-entity & `.internal` email cases) |
| Input Guardrail Accuracy | `100%` | `100.0%` (`12/12` adversarial & safe queries) |
| Output Leak Guard Accuracy | `100%` | `3/3` |
| Hybrid Retrieval Recall@3 / MRR | `1.00` | `1.00` / `1.00` |
| RBAC Cross-Department Violations | `0` | `0` |

---

## Contributing

Contributions are welcome. Before opening a pull request:

1. Fork the repository and create a feature branch from `main` or `develop`.
2. Install pre-commit hooks locally if desired (`uv run pre-commit install`).
3. Ensure all backend checks (`ruff check`, `ruff format --check`, `mypy app tests evals`, `pytest tests/`, `evals.run_eval --strict`) and frontend checks (`pnpm test`, `pnpm lint`, `pnpm format:check`, `pnpm build`) pass cleanly.
4. Never commit `.env` files, secrets, or real PII test fixtures. GitHub Actions automatically runs backend tests (`>= 85%` coverage), PostgreSQL 16 Alembic migrations, frontend build/tests, `gitleaks`, `pip-audit`, `pnpm audit`, and Trivy image scans on PRs.

---

## Documentation

- [Backend Architecture & Commands](backend/README.md)
- [Frontend Architecture & Commands](frontend/README.md)
- [System Architecture](docs/architecture.md)
- [API Specification](docs/api-specification.md)
- [Database & Vector Schema Design](docs/database-design.md)
- [Docker Deployment Guide](docs/deployment.md)
- [Operational Runbook](docs/runbook.md)
- [Testing Strategy](docs/testing-strategy.md)
- [Changelog](CHANGELOG.md)
