# Changelog

All notable changes to **VaultRAG** are documented in this file.

## [0.2.0] - 2026-12-02

### Security & Authentication
- Migrated authentication from bearer `localStorage` tokens to **HttpOnly cookies** (`vaultrag_access_token`, `vaultrag_refresh_token`) paired with **Double-Submit CSRF** (`vaultrag_csrf_token` / `X-CSRF-Token`) and `Origin` verification.
- Switched password hashing from `bcrypt` to **Argon2id** (`argon2-cffi`), migrated JWT handling to **PyJWT** with strict `exp`/`sub`/`iat`/`iss`/`aud`/`jti` validation, implemented `/api/v1/auth/refresh` rotation and `/api/v1/auth/logout` revocation, and removed timing side-channels on login.
- Enforced department-level document isolation (`tags["department"]`) across PostgreSQL, Qdrant, and Elasticsearch for `admin`, `hr_manager`, and `user` roles.
- Hardened PII redaction: overlapping Presidio span resolution, segment-before-chunking redaction (including section headers), expanded SSN/E.164 phone/salary/medical recognizers, plus `EnterpriseEmailRecognizer` for `.internal`/corporate domains.
- Switched Ollama integration to role-separated `/api/chat` with nonce-delimited `<context>` prompt isolation, strict token budgets, Unicode-normalized sensitive query guardrails, and post-generation PII leak checks.

### Reliability, Database & Observability
- Added FastAPI `lifespan` pool management, released DB connections prior to SSE streaming, offloaded CPU-bound extraction/NER/embeddings via `asyncio.to_thread`, added streaming disk upload validation, and purged raw uploads post-ingestion.
- Added sliding-window `RateLimiter` for auth login, RAG query/streaming, and document upload endpoints.
- Added Phase 2 Alembic migration (`c2a7e4b91d03`) introducing PostgreSQL `CHECK` constraints, case-insensitive email uniqueness, composite audit/redaction indexes, and the `trg_audit_events_immutable` trigger.
- Replaced stub `/ready` check with live 2s-timeout PostgreSQL/Qdrant/Elasticsearch probes, added Prometheus `/metrics`, and wired `structlog` structured JSON logging with `X-Request-ID`.

### Frontend, Tooling & CI
- Enabled TypeScript `"strict": true`, added root `ErrorBoundary`, fixed SSE CRLF/EOF/`401` refresh & polling lifecycle handling, added URL-safe admin/document queries, and improved ARIA/keyboard accessibility.
- Added Ruff security rules (`"S"`), `--cov-fail-under=85`, `mypy app tests evals`, offline security/retrieval evaluation harness (`backend/evals/run_eval.py`), Vitest coverage expansion (`16` frontend tests), PostgreSQL Alembic CI job, and `gitleaks` / `pip-audit` / `pnpm audit` / Trivy CI gates.

## [0.1.0] - 2026-11-26

### Added
- **Foundation & Infrastructure**: Docker Compose stack (PostgreSQL 16, Qdrant v1.16, Elasticsearch 8.14, Ollama) and initial Alembic schema (`95c6e666277a`).
- **Document Ingestion & Hybrid RAG**: PDF/DOCX/TXT extraction, Microsoft Presidio PII redaction (`<TYPE_N>`), Qdrant + Elasticsearch hybrid RRF retrieval, and Ollama SSE streaming.
- **Enterprise Web UI & Compliance**: React 19 + TypeScript + Tailwind UI for Chat, Document Management, User Management, Audit Trail, and OWASP security headers.
