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
    password_hash VARCHAR(255) NOT NULL,       -- Argon2id hash (argon2-cffi)
    role          VARCHAR(50)  NOT NULL DEFAULT 'user'
                  CHECK (role IN ('admin', 'user', 'hr_manager')),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMPTZ
);

CREATE UNIQUE INDEX uq_users_email_lower ON users (lower(email));
CREATE INDEX idx_users_created_at        ON users (created_at);
```

**Notes**:
- `role` is constrained by `CHECK (role IN ('admin', 'user', 'hr_manager'))`.
- `password_hash` stores Argon2id hashes (`argon2-cffi`) only; plaintext passwords are never stored.
- `hr_manager` grants read/query access to `HR` in addition to `General`, `Engineering`, and `Operations` documents.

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

CREATE INDEX idx_documents_uploader              ON documents (uploader_id);
CREATE INDEX idx_documents_status                ON documents (status);
CREATE INDEX idx_documents_upload_ts             ON documents (upload_ts DESC);
CREATE INDEX idx_documents_deleted_at            ON documents (deleted_at);
CREATE INDEX idx_documents_tags                  ON documents USING GIN (tags);
CREATE INDEX idx_documents_tags_department       ON documents ((tags ->> 'department'));
CREATE INDEX idx_documents_active_status_upload  ON documents (status, upload_ts) WHERE deleted_at IS NULL;

-- Enforced constraints: file_size > 0, chunk_count >= 0, deleted_at/status consistency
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
    chunk_id         UUID         REFERENCES chunks(id) ON DELETE CASCADE,
    entity_type      VARCHAR(100) NOT NULL,          -- e.g., 'PERSON', 'EMAIL', 'SALARY'
    placeholder      VARCHAR(100) NOT NULL,          -- e.g., '<PERSON_1>'
    confidence_score NUMERIC(5,4) NOT NULL CHECK (confidence_score >= 0 AND confidence_score <= 1),
    start_char       INTEGER,                        -- position in source text
    end_char         INTEGER,
    detected_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_redaction_logs_document      ON redaction_logs (document_id);
CREATE INDEX idx_redaction_logs_chunk         ON redaction_logs (chunk_id);
CREATE INDEX idx_redaction_logs_type          ON redaction_logs (entity_type);
CREATE INDEX idx_redaction_logs_detected_at   ON redaction_logs (detected_at);
CREATE INDEX idx_redaction_logs_doc_type      ON redaction_logs (document_id, entity_type);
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

-- Audit events are APPEND-ONLY: enforced via PostgreSQL trigger trg_audit_events_immutable
-- (raises exception on UPDATE or DELETE)

CREATE INDEX idx_audit_actor         ON audit_events (actor_id);
CREATE INDEX idx_audit_timestamp     ON audit_events (timestamp DESC);
CREATE INDEX idx_audit_action        ON audit_events (action_type);
CREATE INDEX idx_audit_actor_ts      ON audit_events (actor_id, timestamp);
CREATE INDEX idx_audit_action_ts     ON audit_events (action_type, timestamp);
CREATE INDEX idx_audit_failures      ON audit_events (timestamp) WHERE success IS FALSE;
```

**Action Types**:

| Action Type | Trigger |
|---|---|
| `DOCUMENT_UPLOAD` | Admin uploads a document |
| `DOCUMENT_INDEXED` | Ingestion pipeline indexes document |
| `DOCUMENT_FAILED` | Ingestion pipeline fails |
| `DOCUMENT_DELETE` | Admin soft-deletes a document |
| `QUERY_SUBMITTED` | User submits a chat query |
| `RESPONSE_GENERATED` | LLM generates or refuses a response |
| `USER_LOGIN` | User authenticates (or failed attempt logged) |
| `USER_LOGOUT` | User logs out and revokes tokens |
| `USER_CREATED` | Admin creates a user |
| `USER_UPDATED` | Admin updates a user's role or active status |
| `USER_DEACTIVATED` | Admin deactivates a user |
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
backend/migrations/
  env.py
  versions/
    95c6e666277a_create_initial_database_schema.py
    c2a7e4b91d03_phase2_schema_hardening.py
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
    "department": "HR",
    "chunk_index": 3,
    "text": "<REDACTED CHUNK TEXT>",
    "page_number": 2,
    "section": "Section 3.1 Leave Policy",
    "token_count": 148
  }
}
```

**Notes**:
- `id` is a UUID generated per chunk and matches `chunk.id`.
- Only **redacted** text (`chunk.text_redacted`) is stored in `text`; raw PII is never indexed.
- `document_id` and `department` are indexed as `KEYWORD` payload fields for deletion and RBAC isolation.

### 3.3 Payload Indexes

```python
for field_name in ("document_id", "department"):
    client.create_payload_index(
        collection_name="vaultrag_chunks",
        field_name=field_name,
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
      "chunk_id":    { "type": "keyword" },
      "document_id": { "type": "keyword" },
      "department":  { "type": "keyword" },
      "chunk_index": { "type": "integer" },
      "text":        { "type": "text", "analyzer": "standard" },
      "page_number": { "type": "integer" },
      "section":     { "type": "keyword" },
      "token_count": { "type": "integer" }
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
