# VaultRAG — Architecture Decision Records (ADR)

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — Architecture Decision Records |
| SDLC Phase | Step 3 — Architecture Design |
| Version | 1.0 |
| Status | Active |
| Date | 2026-11-06 |
| Owner | Raiyan Jiyon |

---

## ADR Index

| ADR | Title | Status | Date |
|---|---|---|---|
| ADR-001 | Backend Framework: FastAPI | Accepted | 2026-11-06 |
| ADR-002 | Vector Database: Qdrant | Accepted | 2026-11-06 |
| ADR-003 | Keyword Search Engine: Elasticsearch | Accepted | 2026-11-06 |
| ADR-004 | PII Detection Library: Microsoft Presidio | Accepted | 2026-11-06 |
| ADR-005 | Local LLM Runtime: Ollama | Accepted | 2026-11-06 |
| ADR-006 | Relational Database: PostgreSQL | Accepted | 2026-11-06 |
| ADR-007 | Hybrid Retrieval Fusion: Reciprocal Rank Fusion (RRF) | Accepted | 2026-11-06 |
| ADR-008 | Authentication: JWT with OIDC Migration Path | Accepted | 2026-11-06 |
| ADR-009 | Redaction Placeholder Strategy: Per-Document Counters | Accepted | 2026-11-06 |
| ADR-010 | Sensitive Query Response Strategy: Strict Refusal | Accepted | 2026-11-06 |
| ADR-011 | Containerization: Docker Compose for v0.1 | Accepted | 2026-11-06 |
| ADR-012 | Embedding Model: all-MiniLM-L6-v2 | Accepted | 2026-11-06 |

---

## ADR-001 — Backend Framework: FastAPI

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

VaultRAG requires a backend API server capable of:
- Handling file uploads (multipart)
- Streaming LLM responses (SSE)
- Async I/O for concurrent retrieval operations
- Auto-generated OpenAPI documentation (FR-OPS-002)
- Strong schema validation

### Decision

Use **FastAPI** with **Uvicorn** as the ASGI server and **Pydantic v2** for schema validation.

### Alternatives Considered

| Option | Pros | Cons |
|---|---|---|
| Flask | Simple, battle-tested | Synchronous by default; no auto-OpenAPI; weaker typing |
| Django REST Framework | Full-featured, ORM included | Heavy; synchronous by default; more complex for microservices |
| **FastAPI** ✓ | Native async, auto-OpenAPI, Pydantic v2, Python type hints | Newer; smaller ecosystem than Django |
| Litestar | Very fast, modern | Smaller community; less mature |

### Rationale

FastAPI uniquely combines native async support (critical for concurrent embedding + retrieval operations), auto-generated OpenAPI (required by FR-OPS-002), and Pydantic v2 (strict validation, performance). The Python ecosystem requirement aligns with Presidio (PII), sentence-transformers (embeddings), and Elasticsearch/Qdrant Python clients.

### Consequences

- **Positive**: Clean async codebase; OpenAPI docs free; Pydantic validation reduces bugs.
- **Negative**: Team must be familiar with Python async patterns (`async/await`, `asyncio`).

---

## ADR-002 — Vector Database: Qdrant

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

The system requires a vector store for semantic similarity search over chunk embeddings (FR-RET-001). Candidates must support:
- Self-hosted / on-premises deployment (NFR-DEP-001)
- AES-256 at-rest encryption or volume-level equivalent
- REST and/or gRPC API
- Payload filtering (filter by `document_id`)
- Production-grade stability with ≥ 10,000 documents (NFR-PERF-002)

### Decision

Use **Qdrant** as the vector database.

### Alternatives Considered

| Option | Pros | Cons |
|---|---|---|
| ChromaDB | Simple, Python-native, embedded mode | Limited production features; no native encryption; single-node; weaker filtering |
| Weaviate | Rich features, hybrid search built-in | Complex configuration; heavier resource usage; GraphQL-first |
| Milvus | Highly scalable | Complex to operate; Kubernetes-first; overkill for v0.1 scale |
| pgvector | PostgreSQL extension, single DB | Limited ANN performance; no dedicated vector server |
| **Qdrant** ✓ | FOSS, AES-256 (Qdrant Enterprise or volume), gRPC+REST, payload filtering, snapshots | Separate service to operate |

### Rationale

Qdrant provides the best balance of production-readiness, security (AES-256 encryption), ease of operation (single binary / Docker image), and Python client quality. It supports payload filtering (enabling document-scoped search) and collection snapshots for backup. ChromaDB is insufficient for production workloads.

### Consequences

- **Positive**: Strong security posture; good Python SDK; backup via snapshot API.
- **Negative**: Additional service to manage; Qdrant Enterprise required for server-side AES-256 (alternatively, use volume encryption at the Docker/host level).

---

## ADR-003 — Keyword Search Engine: Elasticsearch

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

Hybrid retrieval (FR-RET-002, FR-RET-003) requires a BM25-capable keyword search engine. The system will run BM25 search over redacted chunk text to complement semantic search.

### Decision

Use **Elasticsearch 8.x** for keyword search.

### Alternatives Considered

| Option | Pros | Cons |
|---|---|---|
| OpenSearch | Fork of ES, FOSS, AWS-native | Smaller ecosystem; some API divergence |
| **Elasticsearch** ✓ | Industry-standard BM25; excellent Python client; proven at scale; rich query DSL | Heavier resource usage; SSPL license (self-hosted use is allowed) |
| Typesense | Lightweight, fast, easy | Less mature BM25; smaller community |
| Tantivy (Rust) | Fast, embedded | No managed service; Python bindings limited |
| SQLite FTS5 | Simple, embedded | Not suitable for production-scale BM25 |

### Rationale

Elasticsearch is the industry-standard choice for BM25 keyword search with a mature Python client (`elasticsearch-py`), excellent query DSL, and proven stability at the target scale (10,000+ documents). The SSPL license permits self-hosted use. Its resource requirements are acceptable given the VaultRAG deployment environment.

### Consequences

- **Positive**: Reliable BM25; powerful query DSL for future enhancement; excellent Python client.
- **Negative**: Resource-heavy (JVM-based); requires separate service; SSPL license awareness.

---

## ADR-004 — PII Detection Library: Microsoft Presidio

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

VaultRAG must detect and redact PII and Sensitive Business Data before any chunk is stored (FR-SEC-001, FR-SEC-002). The solution must:
- Run fully on-premises (no external API calls)
- Support custom entity recognizers (salary, contract values)
- Provide confidence scores (FR-SEC-004)
- Be extensible and open source

### Decision

Use **Microsoft Presidio** (`presidio-analyzer` + `presidio-anonymizer`).

### Alternatives Considered

| Option | Pros | Cons |
|---|---|---|
| AWS Comprehend | Managed, accurate | Sends data to AWS — violates data sovereignty constraint |
| Google Cloud DLP | Managed, comprehensive | Same data egress issue |
| spaCy + custom NER | Flexible | Requires significant custom development for all entity types |
| **Microsoft Presidio** ✓ | FOSS, runs locally, extensible recognizers, confidence scores, Python-native | Requires custom recognizers for business-specific entities (salary, contract) |
| Flair NLP | Good NER | No anonymizer; would need custom pipeline integration |

### Rationale

Presidio is the only enterprise-grade, fully open-source PII detection library that:
1. Runs entirely on-premises (no data egress)
2. Provides a plug-in recognizer architecture for custom entity types
3. Includes both Analyzer (detection) and Anonymizer (replacement) components
4. Returns confidence scores (required for FR-SEC-004)
5. Is production-tested at scale

### Consequences

- **Positive**: Meets all security requirements; extensible for custom entity types.
- **Negative**: False negative risk (mitigated by configurable thresholds + layered detection); requires custom recognizers for salary, contract value, performance rating patterns.

---

## ADR-005 — Local LLM Runtime: Ollama

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

LLM inference must run on customer-controlled infrastructure with no data egress (FR-AI-001, NFR-DEP-001). The runtime must:
- Support multiple open-source LLM models
- Provide a REST API compatible with the backend
- Support CPU and GPU deployment
- Be operable without specialized MLOps expertise (v0.1 target)

### Decision

Use **Ollama** as the default LLM runtime for v0.1. **vLLM** is the recommended alternative for GPU-accelerated production deployments.

### Alternatives Considered

| Option | Pros | Cons |
|---|---|---|
| **Ollama** ✓ | Zero-config, broad model support, REST API, CPU + GPU, Docker image | Lower throughput than vLLM on GPU; single-instance |
| vLLM | High GPU throughput, OpenAI-compatible API, production-ready | Requires GPU; complex configuration; not suitable for CPU-only |
| llama.cpp server | Lightweight, CPU-optimized | Less model variety; more config effort |
| LM Studio | Good UX | No headless/server mode for containers |
| Hugging Face TGI | Production-ready | Requires GPU; complex setup |
| OpenAI API | Easiest integration | Violates data sovereignty — **not permitted** |

### Rationale

Ollama provides the lowest barrier to self-hosted LLM deployment, making it ideal for v0.1. Its Docker image, REST API, and broad model support (Llama 3, Mistral, Gemma) allow teams to deploy without GPU or ML expertise. For Phase 2, vLLM is planned as the production-grade upgrade.

### Migration Path

v0.1: Ollama → Phase 2: vLLM (OpenAI-compatible API makes migration straightforward — same endpoint shape).

### Consequences

- **Positive**: Easy deployment; no GPU required for initial testing; broad model support.
- **Negative**: Lower throughput than GPU-accelerated alternatives; single-instance limits concurrency.

---

## ADR-006 — Relational Database: PostgreSQL

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

VaultRAG requires a relational database for users, document metadata, audit events, and redaction logs, with:
- ACID compliance (critical for audit integrity)
- pgcrypto for at-rest encryption of redaction logs
- Mature Python ORM support (SQLAlchemy)
- JSON/JSONB support for flexible metadata

### Decision

Use **PostgreSQL 16** with **SQLAlchemy (async)** and **Alembic** for migrations.

### Rationale

PostgreSQL is the gold standard for ACID-compliant, open-source relational databases. `pgcrypto` provides native column-level encryption (NFR-SEC-002). JSONB efficiently stores document tags and audit event metadata. Mature async support via `asyncpg` driver is essential for FastAPI performance.

### Consequences

- **Positive**: ACID; pgcrypto; JSONB; Alembic migrations; well-understood operationally.
- **Negative**: Separate service to manage; requires DBA-level attention for tuning at scale.

---

## ADR-007 — Hybrid Retrieval Fusion: Reciprocal Rank Fusion (RRF)

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

Hybrid retrieval (FR-RET-003) merges results from semantic search (Qdrant) and keyword search (Elasticsearch). A fusion strategy must combine ranked lists without requiring score normalization or parameter tuning.

### Decision

Use **Reciprocal Rank Fusion (RRF)** with k=60.

**Formula**: `RRF_score(d) = Σ 1 / (k + rank(d))` summed across retrieval sources.

### Alternatives Considered

| Option | Pros | Cons |
|---|---|---|
| Weighted score sum | Simple | Requires score normalization; sensitive to score distribution differences |
| Learned sparse fusion | High quality | Requires training data; complex |
| **RRF** ✓ | Parameter-free (only k); robust; proven in RAG literature; no normalization needed | Ignores score magnitude |
| CombMNZ | Simple | Less robust than RRF across domains |

### Rationale

RRF is the de facto standard for hybrid search fusion in production RAG systems. It requires no training, no score normalization, and is robust across different query types. k=60 is the well-established default.

### Consequences

- **Positive**: Simple to implement; no training required; robust performance.
- **Negative**: Ignores absolute score magnitude; may miss quality signals in extreme score distributions.

---

## ADR-008 — Authentication: JWT with OIDC Migration Path

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

VaultRAG must authenticate users and enforce RBAC (FR-SEC-005). The identity mechanism is "to be finalized" per requirements. The system should work standalone in v0.1 and integrate with corporate OIDC providers in Phase 2.

### Decision

Use **JWT (HS256/RS256)** for v0.1 with internal user management. Design the auth middleware to be OIDC-compatible for Phase 2 integration with Azure AD, Okta, or similar providers.

### Rationale

JWT is stateless, standard, and straightforward to implement. The OIDC-compatible middleware design (validating JWT claims regardless of issuer) enables a clean migration path to corporate SSO without requiring fundamental architecture changes.

### Consequences

- **Positive**: Works standalone; easy OIDC migration; stateless (no session store needed).
- **Negative**: Token revocation requires blocklist or short expiry; RS256 key rotation needs careful management.

---

## ADR-009 — Redaction Placeholder Strategy: Per-Document Counters

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

FR-SEC-003 defines placeholder format as `<TYPE_N>`. The question is whether counter `N` resets per document or is global across all documents.

### Decision

Use **per-document counters**: the counter resets to 1 for each newly processed document.

**Example**: Document A: `<PERSON_1>`, `<PERSON_2>`. Document B: `<PERSON_1>`, `<PERSON_2>`. Same counter values across documents do NOT imply the same individual.

### Rationale

Per-document counters minimize cross-document inference risk: a user cannot correlate `<PERSON_1>` in Document A with `<PERSON_1>` in Document B. Global counters would allow adversarial inference (e.g., "PERSON_47 always gets the same salary mentions").

This was identified as an open question in the requirements analysis and resolved here with the recommended approach.

### Consequences

- **Positive**: Stronger privacy; prevents cross-document entity correlation.
- **Negative**: Counter values alone don't uniquely identify entities across documents (which is the intended behavior).

---

## ADR-010 — Sensitive Query Response Strategy: Strict Refusal

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

FR-AI-006 requires that queries about redacted sensitive data trigger a refusal. The requirements analysis identified three options:
- (a) **Strict**: "This information is confidential. Contact HR."
- (b) **Partial**: "This employee works in [Department]. Contact HR for salary details."
- (c) **Delayed**: "Please authorize this request with your manager."

### Decision

Use **Strict Refusal (Option a)** for v0.1.

**Standard refusal message**: `"This information is confidential. Please contact HR for assistance."`

### Rationale

Strict refusal is the safest approach for v0.1 when the threat model, role matrix, and sensitive data classification policies are not yet finalized. Partial responses (Option b) risk leaking derived information from placeholder context. Delayed authorization (Option c) requires a workflow system that is out of scope.

Upgrade path: v0.2 may introduce Option b (Partial) with configurable per-role policies once the HR/Manager RBAC extension is implemented.

### Consequences

- **Positive**: Maximum safety; no risk of information leakage through partial responses.
- **Negative**: May frustrate users with legitimate information needs; requires Phase 2 improvement.

---

## ADR-011 — Containerization: Docker Compose for v0.1

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

NFR-DEP-002 requires containerized deployment. The question is whether to target Docker Compose or Kubernetes for v0.1.

### Decision

Use **Docker Compose** for v0.1. Provide Kubernetes manifests in Phase 2.

### Rationale

Docker Compose is sufficient for the v0.1 scale (single-instance, ≤10,000 documents) and dramatically reduces operational complexity for initial deployment. Kubernetes adds significant overhead (cluster management, networking, storage classes) that is not justified for v0.1. The Docker Compose configuration provides a natural migration path to Kubernetes (Kompose or manual manifest authoring).

### Consequences

- **Positive**: Simple deployment; low operational overhead; accessible to smaller teams.
- **Negative**: No horizontal scaling, automatic failover, or rolling updates — acceptable for v0.1.

---

## ADR-012 — Embedding Model: all-MiniLM-L6-v2

**Status**: Accepted  
**Date**: 2026-11-06  
**Deciders**: Raiyan Jiyon

### Context

Semantic search requires an embedding model to convert chunks and queries to vector representations. The model must run locally (no external API calls), be efficient on CPU, and produce good-quality embeddings for English enterprise documents.

### Decision

Use **`all-MiniLM-L6-v2`** (via `sentence-transformers`) as the default embedding model.

| Attribute | Value |
|---|---|
| Dimensions | 384 |
| Max sequence length | 256 tokens |
| Model size | ~90 MB |
| Performance | Strong MTEB benchmark for semantic similarity |

### Alternatives Considered

| Model | Dims | Notes |
|---|---|---|
| `all-MiniLM-L6-v2` ✓ | 384 | Best speed/quality tradeoff for CPU; widely used in RAG |
| `all-mpnet-base-v2` | 768 | Higher quality; 2× larger; slower on CPU |
| `nomic-embed-text` | 768 | Good quality; Ollama-compatible alternative |
| OpenAI `text-embedding-3-small` | 1536 | High quality; **violates data sovereignty — not permitted** |
| Cohere Embed | 1024 | Managed API; **violates data sovereignty** |

### Rationale

`all-MiniLM-L6-v2` provides excellent semantic retrieval quality with minimal resource requirements. Its 384-dimension vectors keep Qdrant storage efficient. The sentence-transformers library runs entirely locally. It is the most common choice in open-source RAG implementations and well-documented.

### Consequences

- **Positive**: Fast inference on CPU; small model footprint; good quality; runs locally.
- **Negative**: 256-token limit may truncate very long chunks (mitigated by appropriate chunk sizing during ingestion).
