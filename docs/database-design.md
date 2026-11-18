# VaultRAG — Database Design

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — Database Design |
| SDLC Phase | Step 3 — Architecture Design |
| Version | 1.0 |
| Status | Draft |
| Date | 2026-11-06 |
| Owner | Raiyan Jiyon |

---

## 1. Overview

VaultRAG uses a **polyglot persistence** strategy with three storage backends:

| Store | Technology | Purpose |
|---|---|---|
| Relational DB | PostgreSQL 16 | Users, roles, document metadata, audit events, redaction logs |
| Vector Store | Qdrant | Chunk embeddings for semantic search |
| Keyword Index | Elasticsearch 8.x | Redacted chunk text for BM25 keyword search |

> **Security Note**: No raw PII or sensitive business data is ever stored in any of these stores. Only redacted text with deterministic placeholders is persisted.

---

## 2. PostgreSQL — Relational Schema

### 2.1 Entity-Relationship Diagram

![Entity relationship diagram](assets/database/entity-relationship-diagram.jpeg)

---

### 2.2 Table Definitions (DDL)

#### Table: `users`

```sql
CREATE TABLE users (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email         VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,       -- bcrypt hash
    role          VARCHAR(50)  NOT NULL DEFAULT 'user'
                  CHECK (role IN ('admin', 'user', 'hr_manager')),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMPTZ
);

CREATE INDEX idx_users_email ON users (email);
CREATE INDEX idx_users_role  ON users (role);
```

**Notes**:
- `role` is an enum-constrained VARCHAR; use a proper `CREATE TYPE` for stricter typing in production.
- `password_hash` stores bcrypt-hashed passwords only; plaintext passwords are never stored.
- `hr_manager` role reserved for Phase 2 fine-grained access control.

---

#### Table: `documents`

```sql
CREATE TABLE documents (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    filename       VARCHAR(500)  NOT NULL,
    original_name  VARCHAR(500)  NOT NULL,
    file_size      BIGINT        NOT NULL,          -- bytes
    mime_type      VARCHAR(100)  NOT NULL,
    upload_ts      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    uploader_id    UUID          NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    tags           JSONB         NOT NULL DEFAULT '{}',
    status         VARCHAR(50)   NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'processing', 'indexed', 'failed', 'deleted')),
    chunk_count    INTEGER,
    error_message  TEXT,
    deleted_at     TIMESTAMPTZ,                     -- soft delete
    created_at     TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_documents_uploader  ON documents (uploader_id);
CREATE INDEX idx_documents_status    ON documents (status);
CREATE INDEX idx_documents_upload_ts ON documents (upload_ts DESC);
CREATE INDEX idx_documents_tags      ON documents USING GIN (tags);

-- Filter out soft-deleted documents efficiently
CREATE INDEX idx_documents_active ON documents (id) WHERE deleted_at IS NULL;
```

**Status State Machine**:
```
pending → processing → indexed
                    ↘ failed
indexed → deleted (soft delete via deleted_at)
```

---

#### Table: `chunks`

```sql
CREATE TABLE chunks (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id    UUID         NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index    INTEGER      NOT NULL,            -- 0-based index within document
    text_redacted  TEXT         NOT NULL,            -- redacted chunk text (no raw PII)
    page_number    INTEGER,
    section        VARCHAR(500),
    char_start     INTEGER,                          -- character offset in original doc
    char_end       INTEGER,
    token_count    INTEGER,                          -- approximate token count
    embedding_id   VARCHAR(255),                    -- Qdrant point ID reference
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    UNIQUE (document_id, chunk_index)
);

CREATE INDEX idx_chunks_document_id ON chunks (document_id);
```

**Notes**:
- `text_redacted` contains only redacted text. Original text is **never stored**.
- `embedding_id` links this record to the corresponding vector in Qdrant.
- `UNIQUE (document_id, chunk_index)` prevents duplicate chunk insertion during retries.

---

#### Table: `redaction_logs`

```sql
CREATE TABLE redaction_logs (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id      UUID         NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_id         UUID         REFERENCES chunks(id) ON DELETE SET NULL,
    entity_type      VARCHAR(100) NOT NULL,          -- e.g., 'PERSON', 'EMAIL', 'SALARY'
    placeholder      VARCHAR(100) NOT NULL,          -- e.g., '<PERSON_1>'
    confidence_score NUMERIC(5,4) NOT NULL,          -- 0.0000 to 1.0000
    start_char       INTEGER,                        -- position in original chunk text
    end_char         INTEGER,
    detected_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- pgcrypto encryption applied at application layer for this table's sensitive references
-- Use: pgp_sym_encrypt(placeholder::text, key) if storing original value mapping (Phase 2)

CREATE INDEX idx_redaction_logs_document ON redaction_logs (document_id);
CREATE INDEX idx_redaction_logs_chunk    ON redaction_logs (chunk_id);
CREATE INDEX idx_redaction_logs_type     ON redaction_logs (entity_type);
```

**Notes**:
- Redaction logs do **not** store original entity values in v0.1.
- If placeholder-to-original mapping is required (Phase 2 Admin audit feature), use `pgp_sym_encrypt` on the original value column.

---

#### Table: `audit_events`

```sql
CREATE TABLE audit_events (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id            UUID         REFERENCES users(id) ON DELETE SET NULL,
    actor_email         VARCHAR(255),               -- denormalized for log durability
    action_type         VARCHAR(100) NOT NULL,      -- see action type enum below
    timestamp           TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    ip_address          INET,
    user_agent          TEXT,
    request_metadata    JSONB        NOT NULL DEFAULT '{}',
    response_metadata   JSONB        NOT NULL DEFAULT '{}',
    source_refs         JSONB        NOT NULL DEFAULT '[]',
    success             BOOLEAN      NOT NULL DEFAULT TRUE,
    error_detail        TEXT
);

-- Audit events are APPEND-ONLY: no UPDATE or DELETE permissions granted
-- Enforce via PostgreSQL row-level security or application-level policy

CREATE INDEX idx_audit_actor      ON audit_events (actor_id);
CREATE INDEX idx_audit_timestamp  ON audit_events (timestamp DESC);
CREATE INDEX idx_audit_action     ON audit_events (action_type);
CREATE INDEX idx_audit_success    ON audit_events (success);
```

**Action Types**:

| Action Type | Trigger |
|---|---|
| `DOCUMENT_UPLOAD` | Admin uploads a document |
| `DOCUMENT_DELETE` | Admin deletes a document |
| `QUERY_SUBMITTED` | User submits a chat query |
| `RESPONSE_GENERATED` | LLM generates a response |
| `USER_LOGIN` | User authenticates |
| `USER_LOGOUT` | User logs out |
| `ACCESS_DENIED` | RBAC check fails |

**`request_metadata` Example**:
```json
{
  "query_text": "What is the leave policy?",
  "document_ids_retrieved": ["uuid-1", "uuid-2"],
  "retrieval_strategy": "hybrid"
}
```

**`source_refs` Example**:
```json
[
  {"document_id": "uuid-1", "chunk_index": 3, "page": 2},
  {"document_id": "uuid-2", "chunk_index": 7, "page": 5}
]
```

---

### 2.3 Database Migrations

Managed via **Alembic** (SQLAlchemy migration tool).

```
migrations/
  env.py
  versions/
    001_initial_schema.py
    002_add_redaction_logs.py
    003_add_audit_events_indexes.py
```

**Migration policy**:
- All schema changes via Alembic migrations — no manual DDL in production.
- Migrations are idempotent (use `IF NOT EXISTS`, `CREATE INDEX CONCURRENTLY`).
- Backward-incompatible changes require a multi-step migration (additive first).

---

### 2.4 Connection Pooling and Performance

| Parameter | Value |
|---|---|
| Connection pool | SQLAlchemy `AsyncEngine` with `asyncpg` |
| Pool size | 10 (min) / 20 (max) |
| Pool timeout | 30 seconds |
| Statement timeout | 10 seconds (per query) |
| Indexes | Covered above per table |

---

## 3. Qdrant — Vector Store Schema

### 3.1 Collection: `vaultrag_chunks`

```json
{
  "collection_name": "vaultrag_chunks",
  "vectors": {
    "size": 384,
    "distance": "Cosine"
  },
  "optimizers_config": {
    "default_segment_number": 4
  },
  "replication_factor": 1
}
```

### 3.2 Point Structure

Each point in Qdrant represents one chunk:

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "vector": [0.023, -0.145, 0.882, ...],
  "payload": {
    "chunk_id": "postgres-chunk-uuid",
    "document_id": "postgres-document-uuid",
    "chunk_index": 3,
    "page_number": 2,
    "section": "Section 3.1 Leave Policy",
    "document_filename": "hr_policy_2026.pdf",
    "created_at": "2026-11-06T10:00:00Z"
  }
}
```

**Notes**:
- `id` is a UUID generated per chunk and stored as `embedding_id` in `chunks` table.
- `payload` fields are indexed for filtering (e.g., filter by `document_id` for document-scoped search).
- Payload does **not** include `text_redacted` to avoid duplication; retrieve from PostgreSQL or ES when needed.

### 3.3 Payload Indexes

```python
# Create payload indexes for efficient filtering
client.create_payload_index(
    collection_name="vaultrag_chunks",
    field_name="document_id",
    field_schema=PayloadSchemaType.KEYWORD,
)
```

---

## 4. Elasticsearch — Keyword Index Schema

### 4.1 Index: `vaultrag_chunks`

```json
{
  "settings": {
    "number_of_shards": 1,
    "number_of_replicas": 0,
    "analysis": {
      "analyzer": {
        "english_analyzer": {
          "type": "standard",
          "stopwords": "_english_"
        }
      }
    },
    "similarity": {
      "default": {
        "type": "BM25",
        "k1": 1.2,
        "b": 0.75
      }
    }
  },
  "mappings": {
    "properties": {
      "chunk_id":          { "type": "keyword" },
      "document_id":       { "type": "keyword" },
      "chunk_index":       { "type": "integer" },
      "text_redacted":     { "type": "text", "analyzer": "english_analyzer" },
      "page_number":       { "type": "integer" },
      "section":           { "type": "text", "fields": { "keyword": { "type": "keyword" } } },
      "document_filename": { "type": "keyword" },
      "created_at":        { "type": "date" }
    }
  }
}
```

### 4.2 Query Pattern

```json
{
  "query": {
    "multi_match": {
      "query": "annual leave policy days",
      "fields": ["text_redacted^2", "section^1.5"],
      "type": "best_fields"
    }
  },
  "size": 20
}
```

---

## 5. Data Retention and Archival Policy

| Data Type | Retention | Enforcement |
|---|---|---|
| Documents (files) | 3 years from upload | Soft delete → hard delete via scheduled job |
| Chunks (PostgreSQL + ES + Qdrant) | Linked to document lifecycle | Cascade delete on document hard delete |
| Redaction Logs | 3 years | Cascade delete with document |
| Audit Events | 7 years | No delete; archive to cold storage after 3 years |

> These are recommended values per GDPR baseline; confirm with DPO before implementation.

---

## 6. Backup and Recovery

| Component | Backup Strategy | RPO | RTO |
|---|---|---|---|
| PostgreSQL | Daily `pg_dump` + WAL archiving | 1 hour | 4 hours |
| Qdrant | Snapshot API (`POST /collections/{name}/snapshots`) | Daily | 2 hours |
| Elasticsearch | Snapshot to local volume or S3-compatible store | Daily | 2 hours |

---

## 7. Security Controls

| Control | Implementation |
|---|---|
| Redaction log at-rest encryption | PostgreSQL `pgcrypto` extension; encrypt sensitive columns |
| Qdrant at-rest encryption | AES-256 volume-level or Qdrant Enterprise |
| Audit log immutability | App-level: no UPDATE/DELETE on `audit_events`; DB-level: revoke privileges |
| Connection security | All DB connections over private Docker network; TLS for external connections |
| Credential management | DB passwords in environment variables / Docker secrets; never hardcoded |
