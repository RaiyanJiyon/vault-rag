# VaultRAG Backend

FastAPI backend powering VaultRAG's zero-PII ingestion, hybrid retrieval, department-isolated RBAC, grounded RAG streaming, immutable audit logging, and observability endpoints.

## Core Architecture

- **Authentication & Sessions** (`app/core/security.py`, `app/api/v1/endpoints/auth.py`):
  - **Argon2id** password hashing via `argon2-cffi` (no 72-byte bcrypt ceiling; timed mitigation on unknown accounts).
  - Short-lived **PyJWT** access cookies (`15m`) + rotating **HttpOnly** refresh cookies (`7d`) with server-side `jti` revocation.
  - **Double-Submit CSRF** protection (`vaultrag_csrf_token` cookie + `X-CSRF-Token` header) plus `Origin` validation in [main.py](app/main.py).
- **Department-Level RBAC** (`app/core/permissions.py`):
  - `admin`: all departments and full ingestion/user/audit management.
  - `hr_manager`: read/query access to `HR`, `General`, `Engineering`, `Operations`.
  - `user`: read/query access to `General`, `Engineering`, `Operations`.
  - Enforced consistently across PostgreSQL, Qdrant vector filters, and Elasticsearch BM25 filters.
- **Zero-PII Ingestion Pipeline** (`app/services/ingestion.py`, `app/services/redaction/`):
  - 3-layer streaming validation (`.pdf`, `.docx`, `.txt`, magic bytes, ZIP-bomb cap, UUID disk storage, raw upload cleanup post-indexing).
  - Segment-level Microsoft Presidio + custom high-confidence recognizers (`EnterpriseEmailRecognizer`, salary, SSN, E.164 phones, medical, bank/account) with overlap resolution before `<TYPE_N>` placeholder-safe chunking.
- **Hybrid RAG & Guardrails** (`app/services/retrieval/`, `app/services/rag/`, `app/services/guardrails/`):
  - Concurrent Qdrant semantic search (`all-MiniLM-L6-v2`) + Elasticsearch BM25 merged with Reciprocal Rank Fusion (`rrf_k=60`) and graceful single-backend fallback.
  - Role-separated Ollama `/api/chat` prompting with nonce-delimited `<context>` boundaries, token budgeting, Unicode-normalized sensitive-query refusal, and post-generation leak checks.
- **Database, Rate Limiting & Observability**:
  - Async SQLAlchemy 2.0 + Alembic migrations ([migrations/](migrations/)) with `trg_audit_events_immutable` trigger, `CHECK` constraints, and composite indexes.
  - Sliding-window `RateLimiter` on login, query/stream, and upload routes.
  - `structlog` JSON logging with `X-Request-ID`, dependency-verified `GET /ready` (PostgreSQL, Qdrant, Elasticsearch), and Prometheus text exposition at `GET /metrics`.

## Local Commands

Run from `backend/` after preparing the repository-root `.env` file and starting its configured PostgreSQL, Qdrant, and Elasticsearch services:

```bash
# Install locked dependencies
uv sync --locked

# Apply PostgreSQL migrations
uv run alembic upgrade head

# Create the first administrator (only when the users table is empty)
uv run python -m app.cli create-admin

# Start API development server
uv run uvicorn app.main:app --reload --port 8001

# Quality checks & tests
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests evals
uv run pytest tests/
uv run python -m evals.run_eval --strict
```

There is no public sign-up route. The initial admin command prompts for an email and password; after the first account exists, admins can add other users in the application.
