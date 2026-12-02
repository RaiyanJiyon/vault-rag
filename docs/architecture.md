# VaultRAG — Architecture Document

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — System Architecture |
| SDLC Phase | Step 3 — Architecture Design |
| Version | 1.0 |
| Status | Draft |
| Date | 2026-11-06 |
| Owner | Raiyan Jiyon |

---

## 1. Architecture Goals and Principles

| Principle | Description |
|---|---|
| **Data Sovereignty** | No document content leaves customer-controlled infrastructure at any stage. |
| **Privacy-by-Design** | PII and Sensitive Business Data are redacted at the earliest possible stage — immediately after text extraction, before any storage or indexing. |
| **Defense-in-Depth** | RBAC at the API layer, encrypted storage, audit trails, and output filtering provide layered security. |
| **Modularity** | Each concern (ingestion, redaction, retrieval, inference, audit) is a distinct service or module with a well-defined interface. |
| **Operational Simplicity** | v0.1 targets Docker Compose deployment; Kubernetes support in Phase 2. |
| **Auditability** | Every security-relevant event is recorded with actor identity, action, timestamp, and resource references. |

---

## 2. High-Level Architecture

![High-level architecture](assets/architecture/high-level-architecture.png)

---

## 3. Component Description

### 3.1 Client Layer — React SPA

| Attribute | Detail |
|---|---|
| Technology | React 19, TypeScript (`strict: true`), Tailwind CSS |
| Communication | REST API (`credentials: 'include'` + `X-CSRF-Token`), SSE for streaming responses |
| Auth | JWT in `HttpOnly` cookies (`vaultrag_access_token` / `vaultrag_refresh_token`) + Double-Submit CSRF (`vaultrag_csrf_token`); zero `localStorage` tokens |

**Views**:
- **Chat UI**: Text input, streaming response display, source citation panel.
- **Document Manager**: Upload form (Admin), document list table, delete button (Admin).
- **Admin Dashboard**: Analytics charts (query volume, top documents, redaction stats), compliance event feed.

---

### 3.2 Backend API — FastAPI

| Attribute | Detail |
|---|---|
| Technology | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0 (async) |
| Auth | `PyJWT` (`HS256`/`HS384`/`HS512`, 15m access + 7d rotating refresh cookies with `jti` revocation), `argon2-cffi` (Argon2id), Double-Submit CSRF, Department-level RBAC |
| API Style | RESTful HTTP + SSE (`StreamingResponse`) |
| Docs | OpenAPI/Swagger at `/docs` and `/redoc` (disabled in production) |

**Modules**:

| Module | Responsibility |
|---|---|
| `auth` | JWT validation, RBAC enforcement, user session management |
| `ingestion` | File upload, format detection, text extraction, chunking |
| `redaction` | PII detection (Presidio), entity replacement with placeholders, redaction log persistence |
| `indexing` | Write redacted chunks to Qdrant (embeddings) and Elasticsearch (text) |
| `retrieval` | Semantic search (Qdrant), keyword search (Elasticsearch), hybrid fusion (RRF) |
| `reranking` | Optional cross-encoder reranking of top-K candidates |
| `rag` | Prompt construction, LLM call, response parsing, source attribution |
| `audit` | Write audit events to PostgreSQL |
| `admin` | Document management, user management, analytics aggregation |

---

### 3.3 PII Redaction Engine

| Attribute | Detail |
|---|---|
| Library | Microsoft Presidio (Analyzer) + custom `PatternRecognizer` suite |
| Custom Recognizers | Salary, contract value, performance rating, bank/account/routing numbers, E.164 phone, US SSN, medical records, `EnterpriseEmailRecognizer` |
| Confidence Threshold | `0.80` (configurable via `REDACTION_CONFIDENCE_THRESHOLD`; custom patterns scored `0.85–0.90`) |
| Placeholder Strategy | Overlap-resolved, pre-chunking segment + header pass with per-document `<TYPE_N>` counters |
| Output | Redacted text string + `List[RedactionLogEntry]` |

**Processing Flow**:
![Processing flow](assets/architecture/processing-flow.jpeg)

---

### 3.4 Retrieval Subsystem

#### 3.4.1 Vector Store — Qdrant

| Attribute | Detail |
|---|---|
| Purpose | Semantic similarity search over chunk embeddings |
| Embedding Model | `all-MiniLM-L6-v2` (default, 384-dim) or `nomic-embed-text` |
| Distance Metric | Cosine similarity |
| Collection | `vaultrag_chunks` |
| Payload | `chunk_id`, `document_id`, `page_number`, `section` |

#### 3.4.2 Keyword Index — Elasticsearch

| Attribute | Detail |
|---|---|
| Purpose | BM25 keyword search over redacted chunk text |
| Index | `vaultrag_chunks` |
| Analyzer | Standard English analyzer with stop words |
| Ranking | BM25 (default Elasticsearch similarity) |

#### 3.4.3 Hybrid Fusion

| Strategy | Detail |
|---|---|
| Algorithm | Reciprocal Rank Fusion (RRF): `score(d) = Σ 1/(k + rank(d))` where k=60 |
| Top-K per source | 20 candidates from each of vector and keyword search |
| Final top-K returned | 5–10 (configurable) |

---

### 3.5 RAG Pipeline
![RAG Pipeline](assets/architecture/rag-pipeline.jpeg)

---

### 3.6 Data Stores

#### 3.6.1 PostgreSQL

**Purpose**: Relational metadata, users, roles, audit log, redaction log.

| Table | Purpose |
|---|---|
| `users` | User accounts and roles |
| `documents` | Document metadata |
| `chunks` | Chunk metadata (not raw text — raw text in ES/Qdrant) |
| `redaction_logs` | PII detection and placeholder mapping records |
| `audit_events` | Immutable audit trail |

**Security**: pgcrypto for at-rest encryption of `redaction_logs`.

#### 3.6.2 Qdrant

**Purpose**: Vector embeddings for semantic search.

**Security**: AES-256 at-rest encryption (Qdrant Enterprise or volume-level encryption).

#### 3.6.3 Elasticsearch

**Purpose**: BM25 keyword search over redacted chunk text.

**Security**: TLS + Basic Auth for Elasticsearch access; volume-level encryption.

---

### 3.7 Local LLM Runtime

| Attribute | Detail |
|---|---|
| Runtime | Ollama (default, CPU/GPU) or vLLM (GPU-accelerated, production) |
| Default Model | `llama3.2:3b` (Ollama) |
| Interface | REST API (`POST /api/chat` with separated `system` and `user` roles, nonce-delimited `<context>`) |
| Streaming | Supported via chunked transfer encoding |
| Isolation | Runs in private Docker network; no external internet access required |

---

## 4. Deployment Architecture (v0.1 — Docker Compose)

```yaml
# Logical service topology
services:
  frontend:      React SPA served by Nginx
  api:           FastAPI backend
  postgres:      PostgreSQL 16
  qdrant:        Qdrant vector database
  elasticsearch: Elasticsearch 8.x
  ollama:        Ollama LLM runtime
```

**Network**: All services communicate on a private Docker bridge network. Only `frontend` (port 80/443) and optionally `api` (port 8000) are exposed to the host.

---

## 5. Security Architecture

### 5.1 Authentication and Authorization Flow
![Authentication and Authorization Flow](assets/architecture/auth_flow.jpeg)

### 5.2 Data Flow Security Boundaries

| Boundary | Protection |
|---|---|
| Browser ↔ Backend API | TLS 1.3+, JWT |
| Backend API ↔ PostgreSQL | Private Docker network, pgcrypto at rest |
| Backend API ↔ Qdrant | Private Docker network, AES-256 at rest |
| Backend API ↔ Elasticsearch | Private Docker network, TLS + BasicAuth |
| Backend API ↔ Ollama | Private Docker network only |
| Redacted chunks stored | Contains NO original PII |
| Audit log | Append-only, pgcrypto encrypted |

### 5.3 Sensitive Data Lifecycle
![Sensitive Data Lifecycle](assets/architecture/sensitive-data-lifecycle.jpeg)

> **Critical**: Raw PII text is **never written to disk** outside the uploaded file storage (which may be ephemeral/deleted post-processing).

---

## 6. Cross-Cutting Concerns

### 6.1 Logging

- **Format**: Structured JSON logs via Python `structlog`
- **Fields**: `timestamp`, `level`, `service`, `trace_id`, `user_id`, `action`, `latency_ms`, `error`
- **Outputs**: stdout (Docker log driver → ELK/Loki in production)

### 6.2 Error Handling

- All API errors return RFC 7807 Problem Details JSON
- Ingestion failures trigger rollback of partial state (chunks deleted, vector/ES records cleaned)
- LLM timeout triggers graceful degradation with error message to user

### 6.3 Observability
- Health & Readiness: `GET /health` (liveness) and `GET /ready` (2s-timeout PostgreSQL, Qdrant, and Elasticsearch checks)
- Metrics: Prometheus text exposition endpoint (`GET /metrics`) tracking HTTP latency/counts, RAG query outcomes/duration, PII redactions, and document ingestion status
- Correlation: `X-Request-ID` header + `structlog` contextvars binding

### 6.4 Configuration Management

- Environment variables via `.env` file (Docker Compose) or Kubernetes Secrets
- Sensitive config (DB passwords, JWT secret) never committed to version control
- Configuration schema validated at startup via Pydantic Settings

---

## 7. Architecture Decision Summary

| Decision | Choice | Rationale |
|---|---|---|
| Backend framework | FastAPI | Async, OpenAPI auto-gen, Pydantic validation, Python ecosystem |
| Vector DB | Qdrant | FOSS, production-grade, AES-256 at rest, gRPC + REST |
| Keyword search | Elasticsearch | Industry-standard BM25, robust Python client |
| PII detection | Microsoft Presidio | FOSS, extensible, multi-language, enterprise-tested |
| LLM runtime | Ollama | Zero-config local LLM, broad model support, REST API |
| Database | PostgreSQL | ACID compliance, pgcrypto, robust ORM support |
| Hybrid fusion | RRF | Parameter-free, proven in RAG literature |
| Auth | JWT (HS256/RS256) | Stateless, standard, easy OIDC migration path |

> See `ADR.md` for detailed Architecture Decision Records.
