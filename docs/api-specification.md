# VaultRAG — API Specification

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — API Specification |
| SDLC Phase | Step 3 — Architecture Design |
| Version | 1.0 |
| Status | Draft |
| Date | 2026-11-06 |
| Owner | Raiyan Jiyon |
| Spec Format | OpenAPI 3.1 (this document is a human-readable companion) |

---

## 1. Overview

The VaultRAG REST API is built with **FastAPI** and auto-generates an OpenAPI 3.1 specification available at:
- Interactive Swagger UI: `GET /docs`
- ReDoc UI: `GET /redoc`
- Raw OpenAPI JSON: `GET /openapi.json`

### 1.1 Base URL

```
https://{host}:{port}/api/v1
```

Default for local development: `http://127.0.0.1:8000/api/v1` (or proxied via `http://localhost:5173/api/v1`)

### 1.2 Authentication & CSRF Protection

All protected endpoints authenticate via `HttpOnly` JWT cookies (`vaultrag_access_token` and `vaultrag_refresh_token`), with optional `Authorization: Bearer <jwt_token>` support for API/automated clients. Cookie-authenticated mutating requests (`POST`, `PATCH`, `DELETE` outside `/api/v1/auth/login`) additionally enforce **Double-Submit CSRF** validation (`vaultrag_csrf_token` cookie matching the `X-CSRF-Token` header) and `Origin` checks.

JWT claims:
```json
{
  "sub": "user-uuid",
  "email": "user@company.com",
  "role": "admin | user | hr_manager",
  "type": "access",
  "iss": "vaultrag",
  "aud": "vaultrag-api",
  "jti": "token-uuid",
  "iat": 1746489600,
  "exp": 1746490500
}
```

### 1.3 Common Response Codes

| Code | Meaning |
|---|---|
| `200 OK` | Successful read/update |
| `201 Created` | Resource successfully created |
| `204 No Content` | Successful delete with no body |
| `400 Bad Request` | Validation error (Pydantic) |
| `401 Unauthorized` | Missing or invalid JWT |
| `403 Forbidden` | Authenticated but insufficient role |
| `404 Not Found` | Resource does not exist |
| `409 Conflict` | Duplicate resource |
| `413 Payload Too Large` | File exceeds 50 MB limit |
| `415 Unsupported Media Type` | Invalid file type |
| `422 Unprocessable Entity` | Request body schema error |
| `429 Too Many Requests` | Rate limit exceeded |
| `500 Internal Server Error` | Unexpected server error |

### 1.4 Error Response Schema

All errors follow [RFC 7807 Problem Details](https://www.rfc-editor.org/rfc/rfc7807):

```json
{
  "type": "https://vaultrag.internal/errors/validation-error",
  "title": "Validation Error",
  "status": 422,
  "detail": "file_size must be <= 52428800 bytes",
  "instance": "/api/v1/documents",
  "trace_id": "abc123def456"
}
```

---

## 2. Authentication Endpoints

### `POST /api/v1/auth/login`

Authenticate user and receive JWT tokens.

**Request Body** (`application/json`):
```json
{
  "email": "alice@company.com",
  "password": "secretpassword"
}
```

**Response `200 OK`** (sets `vaultrag_access_token`, `vaultrag_refresh_token` `HttpOnly` cookies + readable `vaultrag_csrf_token` cookie):
```json
{
  "token_type": "bearer",
  "expires_in": 900,
  "user": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "email": "alice@company.com",
    "role": "admin"
  }
}
```

**Response `401 Unauthorized`**: Invalid credentials (or inactive account).

---

### `POST /api/v1/auth/refresh`

Rotate `HttpOnly` refresh and access cookies using the current `vaultrag_refresh_token` cookie (requires `X-CSRF-Token` header). Consumed refresh `jti` is revoked immediately.

**Response `200 OK`**: Same schema as `/auth/login`.

---

### `POST /api/v1/auth/logout`

Revoke active access/refresh `jti` identifiers, clear auth/CSRF cookies, and record `USER_LOGOUT` in `audit_events`.

**Response `204 No Content`**

---

### `GET /api/v1/auth/me`

Return the authenticated user's active profile derived from the current session cookie.

**Response `200 OK`**:
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "email": "alice@company.com",
  "role": "admin"
}
```

---

## 3. Document Management Endpoints

### `POST /api/v1/documents` 🔒 Admin only

Upload a new document for ingestion.

**Authorization**: `role == admin`

**Request**: `multipart/form-data`

| Field | Type | Required | Description |
|---|---|---|---|
| `file` | File | Yes | PDF, DOCX, or TXT file; max 50 MB |
| `tags` | JSON string | No | `{"department": "HR", "type": "policy"}` |

**Response `201 Created`**:
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "filename": "hr_policy_2026.pdf",
  "file_size": 1048576,
  "mime_type": "application/pdf",
  "upload_ts": "2026-11-06T10:00:00Z",
  "uploader_id": "user-uuid",
  "tags": {"department": "HR"},
  "status": "pending",
  "message": "Document uploaded. Ingestion pipeline started."
}
```

**Errors**:
- `403` — User is not Admin
- `413` — File exceeds 50 MB
- `415` — File type not PDF/DOCX/TXT

**Side Effects**:
- Triggers async ingestion pipeline (parse → redact → embed → index)
- Records `DOCUMENT_UPLOAD` audit event

---

### `GET /api/v1/documents` 🔒 All authenticated users

List all non-deleted documents.

**Query Parameters**:

| Param | Type | Default | Description |
|---|---|---|---|
| `page` | int | 1 | Page number |
| `page_size` | int | 20 | Items per page (max 100) |
| `status` | string | — | Filter by status (`indexed`, `processing`, etc.) |
| `department` | string | — | Filter by `tags.department` |
| `sort` | string | `upload_ts:desc` | Sort field and direction |

**Response `200 OK`**:
```json
{
  "total": 142,
  "page": 1,
  "page_size": 20,
  "items": [
    {
      "id": "550e8400-...",
      "filename": "hr_policy_2026.pdf",
      "file_size": 1048576,
      "upload_ts": "2026-11-06T10:00:00Z",
      "uploader_id": "user-uuid",
      "tags": {"department": "HR"},
      "status": "indexed",
      "chunk_count": 47
    }
  ]
}
```

---

### `GET /api/v1/documents/{document_id}` 🔒 All authenticated users

Get metadata for a single document.

**Path Parameters**:
- `document_id` (UUID)

**Response `200 OK`**:
```json
{
  "id": "550e8400-...",
  "filename": "hr_policy_2026.pdf",
  "file_size": 1048576,
  "mime_type": "application/pdf",
  "upload_ts": "2026-11-06T10:00:00Z",
  "uploader": {
    "id": "user-uuid",
    "email": "admin@company.com"
  },
  "tags": {"department": "HR"},
  "status": "indexed",
  "chunk_count": 47,
  "redaction_summary": {
    "total_entities_redacted": 23,
    "entity_breakdown": {
      "PERSON": 10,
      "EMAIL": 5,
      "SALARY": 8
    }
  }
}
```

**Errors**: `404` if not found or soft-deleted.

---

### `DELETE /api/v1/documents/{document_id}` 🔒 Admin only

Soft-delete a document and remove its chunks from all indexes.

**Authorization**: `role == admin`

**Response `204 No Content`**

**Side Effects**:
- Sets `documents.deleted_at = NOW()`
- Deletes associated records from Qdrant, Elasticsearch, and `chunks` table
- Records `DOCUMENT_DELETE` audit event

**Errors**:
- `403` — Not Admin
- `404` — Document not found

---

### `GET /api/v1/documents/{document_id}/chunks` 🔒 Admin only

List redacted chunks for a document (Admin inspection).

**Response `200 OK`**:
```json
{
  "document_id": "550e8400-...",
  "chunks": [
    {
      "id": "chunk-uuid",
      "chunk_index": 0,
      "text_redacted": "<PERSON_1> is the department head with salary <SALARY_1>.",
      "page_number": 1,
      "section": "Introduction",
      "token_count": 42
    }
  ]
}
```

---

## 4. Query / Chat Endpoints

### `POST /api/v1/query` 🔒 All authenticated users

Submit a natural-language query and receive a RAG-generated answer.

**Request Body** (`application/json`):
```json
{
  "query": "What is the annual leave policy for new employees?",
  "options": {
    "top_k": 5,
    "retrieval_strategy": "hybrid",
    "rerank": false,
    "stream": false
  }
}
```

**Request Schema**:

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `query` | string | Yes | — | User's natural-language question (max 2000 chars) |
| `options.top_k` | int | No | 5 | Number of chunks to retrieve (1–20) |
| `options.retrieval_strategy` | enum | No | `hybrid` | `semantic`, `keyword`, or `hybrid` |
| `options.rerank` | bool | No | false | Enable cross-encoder reranking |
| `options.stream` | bool | No | false | Stream response via SSE |

**Response `200 OK`** (non-streaming):
```json
{
  "query_id": "query-uuid",
  "answer": "New employees are entitled to 15 days of annual leave per year, accruing monthly from their start date.",
  "confidence_score": 87,
  "is_refusal": false,
  "sources": [
    {
      "document_id": "550e8400-...",
      "document_filename": "hr_policy_2026.pdf",
      "chunk_index": 3,
      "page_number": 2,
      "section": "Section 4 - Leave Policy",
      "relevance_score": 0.94
    }
  ],
  "retrieval_metadata": {
    "strategy": "hybrid",
    "chunks_retrieved": 5,
    "reranked": false,
    "latency_ms": {
      "retrieval": 210,
      "llm_inference": 1430,
      "total": 1680
    }
  }
}
```

**Refusal Response** (when sensitive data queried):
```json
{
  "query_id": "query-uuid",
  "answer": "This information is confidential. Please contact HR.",
  "confidence_score": null,
  "is_refusal": true,
  "refusal_reason": "SENSITIVE_DATA_QUERY",
  "sources": []
}
```

**Side Effects**:
- Records `QUERY_SUBMITTED` and `RESPONSE_GENERATED` audit events

---

### `POST /api/v1/query/stream` 🔒 All authenticated users

Submit a query and receive a streaming response via Server-Sent Events (SSE).

**Request Body**: Same as `POST /api/v1/query` (stream forced to true).

**Response**: `text/event-stream`

```
event: metadata
data: {"query_id": "query-uuid", "sources": [...], "confidence_score": 87}

event: token
data: {"token": "New "}

event: token
data: {"token": "employees "}

event: token
data: {"token": "are entitled..."}

event: done
data: {"finish_reason": "stop", "latency_ms": 1680}
```

---

## 5. User Management Endpoints (Admin)

### `GET /api/v1/admin/users` 🔒 Admin only

List all users.

**Response `200 OK`**:
```json
{
  "total": 45,
  "items": [
    {
      "id": "user-uuid",
      "email": "alice@company.com",
      "role": "user",
      "created_at": "2026-01-01T00:00:00Z",
      "is_active": true,
      "last_login_at": "2026-11-05T14:22:00Z"
    }
  ]
}
```

---

### `POST /api/v1/admin/users` 🔒 Admin only

Create a new user.

**Request Body**:
```json
{
  "email": "bob@company.com",
  "password": "SecurePass123!",
  "role": "user"
}
```

**Response `201 Created`**:
```json
{
  "id": "new-user-uuid",
  "email": "bob@company.com",
  "role": "user",
  "created_at": "2026-11-06T10:00:00Z",
  "is_active": true
}
```

---

### `PATCH /api/v1/admin/users/{user_id}` 🔒 Admin only

Update a user's role or active status.

**Request Body** (all fields optional):
```json
{
  "role": "admin",
  "is_active": false
}
```

**Response `200 OK`**: Updated user object.

---

### `DELETE /api/v1/admin/users/{user_id}` 🔒 Admin only

Deactivate (soft-delete) a user.

**Response `204 No Content`**

---

## 6. Audit & Compliance Endpoints (Admin)

### `GET /api/v1/admin/audit` 🔒 Admin only

Query the audit event log.

**Query Parameters**:

| Param | Type | Description |
|---|---|---|
| `actor_id` | UUID | Filter by specific user |
| `action_type` | string | Filter by action type |
| `from_ts` | ISO 8601 | Start timestamp |
| `to_ts` | ISO 8601 | End timestamp |
| `page` | int | Page number |
| `page_size` | int | Items per page (max 100) |

**Response `200 OK`**:
```json
{
  "total": 1500,
  "page": 1,
  "page_size": 50,
  "items": [
    {
      "id": "event-uuid",
      "actor_id": "user-uuid",
      "actor_email": "admin@company.com",
      "action_type": "DOCUMENT_UPLOAD",
      "timestamp": "2026-11-06T10:00:00Z",
      "ip_address": "10.0.0.5",
      "request_metadata": {"filename": "hr_policy.pdf"},
      "response_metadata": {"document_id": "doc-uuid"},
      "source_refs": [],
      "success": true
    }
  ]
}
```

---

### `GET /api/v1/admin/analytics` 🔒 Admin only

Retrieve aggregated analytics data.

**Query Parameters**:
- `period`: `day`, `week`, `month` (default: `week`)
- `from_ts`, `to_ts`: ISO 8601 date range

**Response `200 OK`**:
```json
{
  "period": "week",
  "query_volume": {
    "total": 342,
    "by_day": [
      {"date": "2026-11-01", "count": 48},
      {"date": "2026-11-02", "count": 55}
    ]
  },
  "top_documents": [
    {"document_id": "uuid", "filename": "hr_policy.pdf", "query_hits": 128}
  ],
  "redaction_stats": {
    "total_entities_redacted": 1250,
    "by_type": {
      "PERSON": 450,
      "EMAIL": 300,
      "SALARY": 200,
      "PHONE": 300
    }
  }
}
```

---

### `GET /api/v1/admin/compliance` 🔒 Admin only

Retrieve compliance summary.

**Response `200 OK`**:
```json
{
  "total_documents": 142,
  "documents_fully_indexed": 138,
  "documents_failed": 4,
  "total_chunks": 6724,
  "total_pii_redacted": 3421,
  "recent_audit_events": [
    {
      "action_type": "DOCUMENT_UPLOAD",
      "timestamp": "2026-11-06T10:00:00Z",
      "actor_email": "admin@company.com"
    }
  ]
}
```

---

## 7. Health and Operational Endpoints

### `GET /health`

Basic liveness check (no auth required).

**Response `200 OK`**:
```json
{
  "status": "healthy",
  "version": "0.1.0",
  "timestamp": "2026-11-06T10:00:00Z"
}
```

**Response `503 Service Unavailable`** (if critical dependency is down):
```json
{
  "status": "unhealthy",
  "version": "0.1.0",
  "timestamp": "2026-11-06T10:00:00Z"
}
```

---

### `GET /ready`

Dependency readiness check (2s per-check timeout) verifying PostgreSQL, Qdrant, and Elasticsearch connectivity.

**Response `200 OK`**:
```json
{
  "status": "ready",
  "checks": {
    "postgres": "ok",
    "qdrant": "ok",
    "elasticsearch": "ok"
  }
}
```

**Response `503 Service Unavailable`** (if any dependency fails):
```json
{
  "status": "degraded",
  "checks": {
    "postgres": "ok",
    "qdrant": "ok",
    "elasticsearch": "unavailable"
  }
}
```

---

### `GET /metrics`

Prometheus text-format observability metrics (`text/plain; version=0.0.4; charset=utf-8`), exposing `vaultrag_http_requests_total`, `vaultrag_http_request_duration_seconds`, `vaultrag_rag_queries_total`, `vaultrag_rag_query_duration_seconds`, `vaultrag_pii_redactions_total`, and `vaultrag_documents_ingested_total`.

---

## 8. Rate Limiting

Implemented via an in-memory sliding-window `RateLimiter` (`app/core/rate_limit.py`), returning `429 Too Many Requests` with a `Retry-After` header:

| Endpoint Group | Rate Limit | Window |
|---|---|---|
| `POST /api/v1/auth/login` | 10 requests | per minute per client IP |
| `POST /api/v1/query` & `/query/stream` | 30 requests | per minute per client IP |
| `POST /api/v1/documents` | 20 requests | per minute per client IP |

---

## 9. Pagination Convention

All list endpoints use cursor-based offset pagination:

**Request**: `?page=2&page_size=20`

**Response envelope**:
```json
{
  "total": 142,
  "page": 2,
  "page_size": 20,
  "items": [...]
}
```

---

## 10. Versioning Strategy

- API version is embedded in the URL path: `/api/v1/`
- Breaking changes increment the version: `/api/v2/`
- Non-breaking additions (new optional fields, new endpoints) may be added within a version without bumping.
- Deprecated endpoints return `Deprecation` and `Sunset` headers.

---

## 11. OpenAPI Schema (Partial — Key Types)

### DocumentResponse

```yaml
DocumentResponse:
  type: object
  required: [id, filename, original_name, file_size, upload_ts, status]
  properties:
    id:
      type: string
      format: uuid
    filename:
      type: string
    original_name:
      type: string
    file_size:
      type: integer
    mime_type:
      type: string
    upload_ts:
      type: string
      format: date-time
    uploader_id:
      type: string
      format: uuid
    tags:
      type: object
      additionalProperties: true
    status:
      type: string
      enum: [pending, processing, indexed, failed, deleted]
    chunk_count:
      type: integer
      nullable: true
```

### QueryResponse

```yaml
QueryResponse:
  type: object
  required: [query_id, answer, is_refusal, sources]
  properties:
    query_id:
      type: string
      format: uuid
    answer:
      type: string
    confidence_score:
      type: integer
      minimum: 0
      maximum: 100
      nullable: true
    is_refusal:
      type: boolean
    refusal_reason:
      type: string
      nullable: true
    sources:
      type: array
      items:
        $ref: '#/components/schemas/SourceReference'
    retrieval_metadata:
      $ref: '#/components/schemas/RetrievalMetadata'

SourceReference:
  type: object
  properties:
    document_id:
      type: string
      format: uuid
    document_filename:
      type: string
    chunk_index:
      type: integer
    page_number:
      type: integer
      nullable: true
    section:
      type: string
      nullable: true
    relevance_score:
      type: number
      format: float
```
