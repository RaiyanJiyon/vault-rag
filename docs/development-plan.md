# VaultRAG — Development Plan

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — Development Plan |
| SDLC Phase | Step 4 — Planning |
| Version | 1.0 |
| Status | Draft |
| Date | 2026-11-06 |
| Owner | Raiyan Jiyon |

---

## 1. Project Summary

| Attribute | Detail |
|---|---|
| Project | VaultRAG — Secure RAG System |
| Target Version | v0.1 (MVP) |
| Methodology | Iterative / Sprint-based |
| Sprint Length | 2 weeks |
| Estimated Duration | ~12 weeks (6 sprints) |
| Team | 1 Lead Developer + optional contributors |

---

## 2. Work Breakdown Structure (WBS)

```
VaultRAG v0.1
├── Phase 0: Foundation (Sprint 0)
│   ├── Repository & tooling setup
│   ├── Docker Compose skeleton
│   ├── Database schema & migrations
│   └── CI/CD pipeline
│
├── Phase 1: Core Backend (Sprints 1–2)
│   ├── Authentication & RBAC
│   ├── Document ingestion API
│   ├── Text extraction (PDF, DOCX, TXT)
│   └── Chunking pipeline
│
├── Phase 2: Privacy & Indexing (Sprint 3)
│   ├── PII detection (Presidio integration)
│   ├── Redaction pipeline
│   ├── Redaction log persistence
│   ├── Qdrant embedding & indexing
│   └── Elasticsearch keyword indexing
│
├── Phase 3: Retrieval & RAG (Sprint 4)
│   ├── Semantic search (Qdrant)
│   ├── Keyword search (Elasticsearch)
│   ├── Hybrid fusion (RRF)
│   ├── RAG pipeline (prompt + LLM + response)
│   ├── Sensitive query detection & refusal
│   └── Audit event recording
│
├── Phase 4: Frontend & Admin (Sprint 5)
│   ├── React SPA scaffold
│   ├── Chat UI component
│   ├── Document manager view
│   ├── Admin dashboard (audit, compliance)
│   └── SSE streaming integration
│
└── Phase 5: Hardening & Release (Sprint 6)
    ├── Integration tests
    ├── Performance tuning
    ├── Security review
    ├── API documentation finalization
    └── Deployment & runbook
```

---

## 3. Sprint Plan

### Sprint 0 — Foundation (Weeks 1–2)

**Goal**: Working development environment, project skeleton, CI pipeline.

| Task | Description | Priority | Est. (days) |
|---|---|---|---|
| S0-01 | Initialize monorepo structure (`backend/`, `frontend/`, `docs/`, `deploy/`) | High | 0.5 |
| S0-02 | Set up Python virtual environment + `pyproject.toml` (Poetry or uv) | High | 0.5 |
| S0-03 | Configure pre-commit hooks (Black, Ruff, mypy) | High | 0.5 |
| S0-04 | Create Docker Compose skeleton (all services defined, healthchecks) | High | 1.5 |
| S0-05 | Write initial PostgreSQL schema + Alembic migrations | High | 1.5 |
| S0-06 | Configure GitHub Actions CI (lint, type check, unit tests on PR) | Medium | 1.0 |
| S0-07 | Set up `.env.example` and configuration management (Pydantic Settings) | High | 0.5 |
| S0-08 | Create FastAPI app scaffold with health/ready endpoints | High | 0.5 |
| S0-09 | Set up pytest + coverage reporting | High | 0.5 |

**Definition of Done**: `docker compose up` starts all services; `/health` returns 200; CI pipeline passes on a clean PR.

---

### Sprint 1 — Authentication & Ingestion API (Weeks 3–4)

**Goal**: Secure API with file upload capability; no processing yet.

| Task | Description | Priority | Est. (days) |
|---|---|---|---|
| S1-01 | Implement JWT authentication (`POST /auth/login`, token validation middleware) | High | 2.0 |
| S1-02 | Implement RBAC middleware (admin/user roles, 403 enforcement) | High | 1.5 |
| S1-03 | Implement `POST /documents` endpoint (file upload, validation) | High | 1.5 |
| S1-04 | Implement `GET /documents` and `GET /documents/{id}` endpoints | High | 1.0 |
| S1-05 | Implement `DELETE /documents/{id}` (soft delete, Admin only) | High | 1.0 |
| S1-06 | Implement user management endpoints (`GET/POST/PATCH /admin/users`) | Medium | 1.5 |
| S1-07 | Audit event recording for upload and delete actions | High | 1.0 |
| S1-08 | Unit tests: auth middleware, RBAC, file validation | High | 1.5 |

**Definition of Done**: Admin can upload a file and retrieve its metadata; User gets 403 on upload; audit events recorded.

---

### Sprint 2 — Text Extraction & Chunking (Weeks 5–6)

**Goal**: Async ingestion pipeline that extracts and chunks text.

| Task | Description | Priority | Est. (days) |
|---|---|---|---|
| S2-01 | Implement async background task queue (Celery + Redis or FastAPI BackgroundTasks) | High | 1.5 |
| S2-02 | PDF text extraction (PyMuPDF / pdfminer.six) with page metadata | High | 1.5 |
| S2-03 | DOCX text extraction (python-docx) with section detection | High | 1.0 |
| S2-04 | TXT parsing with encoding detection | Medium | 0.5 |
| S2-05 | Text chunking (configurable chunk size/overlap; preserve page/section metadata) | High | 2.0 |
| S2-06 | Persist chunks to PostgreSQL (`chunks` table) | High | 1.0 |
| S2-07 | Update document `status` field through pipeline stages | High | 0.5 |
| S2-08 | Unit tests: extraction accuracy, chunking correctness, metadata preservation | High | 1.5 |

**Definition of Done**: Uploaded PDF is parsed into chunks with accurate page metadata stored in PostgreSQL within 30 seconds of upload.

---

### Sprint 3 — PII Redaction & Indexing (Weeks 7–8)

**Goal**: PII detection, redaction before indexing, vector + keyword stores populated.

| Task | Description | Priority | Est. (days) |
|---|---|---|---|
| S3-01 | Integrate Microsoft Presidio (Analyzer + Anonymizer) | High | 2.0 |
| S3-02 | Implement custom recognizers: salary, contract values, performance ratings | High | 2.0 |
| S3-03 | Implement per-document placeholder counter logic (`<TYPE_N>`) | High | 1.0 |
| S3-04 | Persist redaction logs to PostgreSQL | High | 1.0 |
| S3-05 | Integrate Qdrant: embed redacted chunks (all-MiniLM-L6-v2) + store vectors | High | 2.0 |
| S3-06 | Integrate Elasticsearch: index redacted chunk text with BM25 | High | 1.5 |
| S3-07 | Verify no raw PII stored in Qdrant or Elasticsearch (integration test) | High | 1.0 |
| S3-08 | Unit tests: redaction accuracy per entity type, placeholder format correctness | High | 2.0 |

**Definition of Done**: Uploaded document produces redacted chunks in Qdrant and Elasticsearch; raw PII cannot be found by querying either store; redaction logs persisted.

---

### Sprint 4 — Retrieval & RAG Pipeline (Weeks 9–10)

**Goal**: End-to-end query pipeline returning grounded answers with citations.

| Task | Description | Priority | Est. (days) |
|---|---|---|---|
| S4-01 | Implement semantic search endpoint (Qdrant top-K query) | High | 1.5 |
| S4-02 | Implement keyword search endpoint (Elasticsearch BM25 query) | High | 1.5 |
| S4-03 | Implement hybrid fusion using RRF | High | 1.5 |
| S4-04 | Implement RAG pipeline: prompt construction + Ollama API call | High | 2.0 |
| S4-05 | Implement source attribution in response (document_id, chunk_index) | High | 1.0 |
| S4-06 | Implement sensitive query detection + refusal policy (strict) | High | 1.5 |
| S4-07 | Implement confidence score calculation | Medium | 1.0 |
| S4-08 | Implement SSE streaming for query responses | Medium | 1.5 |
| S4-09 | Record QUERY_SUBMITTED + RESPONSE_GENERATED audit events | High | 0.5 |
| S4-10 | Integration tests: end-to-end query, refusal, citation accuracy | High | 2.0 |

**Definition of Done**: User query returns grounded answer with citations and audit events; sensitive salary query returns refusal message.

---

### Sprint 5 — Frontend (Weeks 11–12)

**Goal**: Functional web UI for all user and admin workflows.

| Task | Description | Priority | Est. (days) |
|---|---|---|---|
| S5-01 | React SPA scaffold (Vite, TypeScript, Tailwind CSS, React Router) | High | 1.0 |
| S5-02 | Login page with JWT auth flow | High | 1.5 |
| S5-03 | Chat UI: input field, streaming response display, source citations panel | High | 3.0 |
| S5-04 | Document manager: list, upload form, delete button (Admin) | High | 2.0 |
| S5-05 | Admin dashboard: query volume chart, top documents, redaction stats | Medium | 2.0 |
| S5-06 | Compliance view: audit event feed, PII summary | Medium | 1.5 |
| S5-07 | Frontend unit tests (React Testing Library) | Medium | 1.5 |

**Definition of Done**: End-to-end user flow works in browser: login → query → view citations → logout; Admin can upload/delete documents.

---

### Sprint 6 — Hardening, Testing & Release (Weeks 13–14... compressed to 2 weeks)

**Goal**: Production-ready v0.1 release.

| Task | Description | Priority | Est. (days) |
|---|---|---|---|
| S6-01 | Full integration test suite (ingestion → redaction → retrieval → RAG) | High | 2.0 |
| S6-02 | Authorization tests (all RBAC scenarios) | High | 1.0 |
| S6-03 | Performance benchmarking (target latencies per NFR-PERF-001) | Medium | 1.0 |
| S6-04 | Security review: OWASP Top 10 checklist, TLS configuration, header hardening | High | 1.5 |
| S6-05 | API documentation review and finalization | High | 0.5 |
| S6-06 | Finalize Docker Compose + `.env.example` for release | High | 0.5 |
| S6-07 | Write operational runbook | High | 1.0 |
| S6-08 | Create GitHub release with changelog | Medium | 0.5 |

**Definition of Done**: All acceptance criteria (AC-001 through AC-007) pass; CI is green; Docker Compose deployment works from scratch following the runbook.

---

## 4. Project Timeline (Gantt Overview)
![Development plan Gantt chart](assets/planning/development-plan-gantt-chart.jpeg)

---

## 5. Milestones

| Milestone | Description | Target Date |
|---|---|---|
| M0 | Development environment ready; CI pipeline green | End of Week 2 |
| M1 | Secure document upload API working with RBAC | End of Week 4 |
| M2 | PII redaction pipeline integrated and tested | End of Week 8 |
| M3 | End-to-end RAG query returns grounded answers | End of Week 10 |
| M4 | Frontend complete; full user workflow functional | End of Week 12 |
| M5 | v0.1 Release — all AC criteria passing | End of Week 14 |

---

## 6. Risks and Mitigations

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
| Presidio false negatives on custom entity types | Medium | High | Tune confidence thresholds; add custom regex recognizers; regression test suite |
| LLM latency exceeds 2s target on CPU | Medium | Medium | Optimize chunk count (top-K); use quantized models; document GPU requirement for production |
| Elasticsearch resource usage impacts development | Low | Medium | Use single-node ES with reduced heap (`-Xms512m -Xmx1g`) in `docker-compose.yml` |
| Qdrant embedding throughput too slow for large ingestion | Low | Medium | Batch embedding calls; use async parallelism; profile and optimize |
| Frontend scope creep | Medium | Low | Strictly limit v0.1 UI to defined views; defer analytics to Sprint 5 optional tasks |

---

## 7. Definition of Done (Global)

A task is "done" when:
1. Code is implemented and passes linting (Ruff), type checking (mypy), and formatting (Black).
2. Unit tests are written and pass with ≥ 80% branch coverage for the modified module.
3. Code is reviewed (self-review for solo developer; PR review when contributors join).
4. Relevant documentation (docstrings, README updates) is updated.
5. CI pipeline is green.

---

## 8. Tech Stack Summary

| Layer | Technology | Version |
|---|---|---|
| Backend | Python + FastAPI | 3.11+ / 0.111+ |
| ORM | SQLAlchemy (async) + asyncpg | 2.0+ |
| Migrations | Alembic | Latest |
| PII Detection | Microsoft Presidio | Latest |
| Embeddings | sentence-transformers (`all-MiniLM-L6-v2`) | Latest |
| Vector DB | Qdrant | 1.9+ |
| Keyword Search | Elasticsearch | 8.x |
| LLM Runtime | Ollama | Latest |
| Relational DB | PostgreSQL | 16 |
| Frontend | React + TypeScript + Tailwind | 18+ |
| Build Tool | Vite | 5+ |
| Containerization | Docker + Docker Compose | 24+ / 2.x |
| CI/CD | GitHub Actions | — |
| Testing (Python) | pytest + pytest-asyncio | Latest |
| Testing (React) | Vitest + React Testing Library | Latest |
| Linting | Ruff + Black + mypy | Latest |
