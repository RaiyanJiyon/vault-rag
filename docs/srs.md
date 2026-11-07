# VaultRAG — Software Requirements Specification (SRS)

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — Software Requirements Specification |
| SDLC Phase | Step 2 — System Design / Requirements Specification |
| Version | 1.0 |
| Status | Draft |
| Date | 2026-11-07 |
| Owner | Raiyan Jiyon |
| Based On | requirement-analysis.md v0.1 |

### Revision History

| Version | Date | Author | Notes |
|---|---|---|---|
| 1.0 | 2026-11-06 | Raiyan | Initial SRS derived from Requirements Analysis |

---

## 1. Introduction

### 1.1 Purpose

This Software Requirements Specification (SRS) describes the functional and non-functional requirements for **VaultRAG**, a secure Retrieval-Augmented Generation system designed for organizations handling sensitive data. It serves as the contractual baseline between stakeholders and the development team.

### 1.2 Scope

VaultRAG enables employees of data-sensitive organizations (e.g., European banks, healthcare firms) to query internal documents using AI-assisted chat, while ensuring all Personally Identifiable Information (PII) and Sensitive Business Data are redacted before storage and never egressed to public LLM providers.

### 1.3 Definitions, Acronyms, and Abbreviations

| Term | Definition |
|---|---|
| PII | Personally Identifiable Information |
| RAG | Retrieval-Augmented Generation |
| LLM | Large Language Model |
| RBAC | Role-Based Access Control |
| BM25 | Best Match 25 — probabilistic keyword ranking function |
| SSE | Server-Sent Events |
| OIDC | OpenID Connect |
| TLS | Transport Layer Security |
| SRS | Software Requirements Specification |
| DPO | Data Protection Officer |
| GDPR | General Data Protection Regulation |

### 1.4 References

- `requirement-analysis.md` — VaultRAG Requirements Analysis v0.1
- GDPR (EU) 2016/679
- OWASP Top 10 Security Risks
- OpenAPI Specification 3.1

### 1.5 Overview

This document is organized as follows:
- **Section 2**: Overall system description
- **Section 3**: Specific functional requirements
- **Section 4**: Non-functional requirements
- **Section 5**: External interface requirements
- **Section 6**: Data requirements
- **Section 7**: Acceptance criteria

---

## 2. Overall Description

### 2.1 Product Perspective

VaultRAG is a self-contained, on-premises or private-cloud deployable system. It integrates:
- A backend API server (Python/FastAPI)
- A vector database (Qdrant)
- A keyword search engine (Elasticsearch)
- A relational database (PostgreSQL)
- A local LLM runtime (Ollama or vLLM)
- A web-based frontend (React)

No document content is transmitted to external/public services during ingestion, storage, retrieval, or inference.

### 2.2 Product Functions

1. **Document Ingestion**: Upload, parse, chunk, and index documents after redaction.
2. **PII/Sensitive Data Redaction**: Detect and replace sensitive entities with deterministic placeholders before indexing.
3. **Hybrid Retrieval**: Semantic (vector) + keyword (BM25) search with optional reranking.
4. **RAG Inference**: Answer user queries using retrieved, redacted chunks with a locally-hosted LLM.
5. **User Interface**: Chat and document management UI for end users and admins.
6. **Audit & Compliance**: Full audit trail for all security-relevant operations.

### 2.3 User Classes and Characteristics

| Role | Description | Permissions |
|---|---|---|
| **Admin** | IT staff, data officers | Upload/delete documents, manage users/roles, view audit logs and compliance dashboards |
| **User** | Employees / knowledge workers | Submit chat queries, view redacted answers with citations |

### 2.4 Operating Environment

- Deployment: Docker Compose (v0.1) or Kubernetes (Phase 2)
- Network: Private LAN or private cloud VPC — no public internet egress required for core operations
- Authentication: JWT tokens; OIDC integration with corporate identity provider (Azure AD, Okta) — TBD
- Hardware: 8 GB+ RAM recommended; GPU optional (accelerates LLM inference)

### 2.5 Design and Implementation Constraints

- All document content **must remain on customer-controlled infrastructure** at all times.
- PII redaction **must occur before** any chunk is stored in the vector or keyword index.
- LLM inference **must not** call external API providers (OpenAI, Anthropic, etc.) for core functionality.
- TLS 1.3+ required for all HTTP traffic.

### 2.6 Assumptions and Dependencies

- PII detection powered by **Microsoft Presidio** or equivalent open-source library.
- Vector database: **Qdrant** (preferred) or ChromaDB.
- Keyword search: **Elasticsearch** with BM25 ranking.
- LLM runtime: **Ollama** (default) or **vLLM** for GPU-accelerated deployments.
- Sentence embedding model runs locally (e.g., `all-MiniLM-L6-v2` or similar).

---

## 3. Functional Requirements

> **Notation**: `Shall` = mandatory. `Should` = preferred / may be deferred.

---

### 3.1 Ingestion and Preprocessing

#### FR-ING-001 — Document Upload *(Shall)*
The system shall allow authenticated Admin users to upload documents in PDF, DOCX, and TXT formats via the web UI or REST API.

**Acceptance Test**: Admin uploads a `.pdf`, `.docx`, and `.txt` file; all three are accepted. A non-Admin user attempting upload receives HTTP 403.

---

#### FR-ING-002 — File Validation *(Shall)*
The system shall validate file type (by MIME type and extension) and enforce a maximum file size limit of **50 MB** per document for v0.1.

**Acceptance Test**: Upload of a 51 MB file returns HTTP 413. Upload of an `.exe` file returns HTTP 415.

---

#### FR-ING-003 — Document Parsing *(Shall)*
The system shall parse uploaded documents into extractable plain text.

- PDF: via `pdfminer.six` or `PyMuPDF`
- DOCX: via `python-docx`
- TXT: direct read with encoding detection

**Acceptance Test**: Parsed text from a known document matches expected content (excluding formatting).

---

#### FR-ING-004 — Chunking and Metadata *(Shall)*
The system shall chunk parsed text into retrievable segments and preserve chunk metadata including:
- `document_id`
- `chunk_index`
- Source location (page number, section header when available)
- Character offsets

**Acceptance Test**: A 10-page PDF produces multiple chunks; each chunk carries correct `document_id` and `page_number`.

---

#### FR-ING-005 — Document Metadata *(Shall)*
The system shall store document-level metadata including:
- `upload_timestamp`
- `uploader_user_id`
- `filename`
- `file_size`
- Optional tags (department, document type, classification)

**Acceptance Test**: After upload, the document record in PostgreSQL contains all required metadata fields.

---

### 3.2 Privacy and Security

#### FR-SEC-001 — Sensitive Data Detection *(Shall)*
The system shall detect the following entity types before indexing:

**PII Types**:
- Person names
- Email addresses
- Phone numbers
- Postal addresses
- ID numbers (SSN, passport, driver's license)
- Date of birth

**Sensitive Business Data Types**:
- Salary / compensation amounts
- Medical / health information
- Bank account numbers
- Contract values
- Performance ratings
- Disciplinary records

**Acceptance Test**: A document containing a name, email, and salary string is processed; all three entity types are detected with confidence ≥ 0.80.

---

#### FR-SEC-002 — Redaction Before Indexing *(Shall)*
The system shall redact all detected PII and Sensitive Business Data **before** storing any chunk in the vector database or Elasticsearch index.

**Acceptance Test**: After ingestion, querying the vector DB and Elasticsearch for a known PII string (e.g., a real email from the uploaded doc) returns zero matches.

---

#### FR-SEC-003 — Deterministic Placeholders *(Shall)*
The system shall replace redacted entities with deterministic, context-aware placeholders scoped **per document** (counter resets on each new document):

| Entity Type | Placeholder Format |
|---|---|
| Person name | `<PERSON_N>` |
| Email | `<EMAIL_N>` |
| Phone | `<PHONE_N>` |
| Address | `<ADDRESS_N>` |
| Salary / Compensation | `<SALARY_N>` |
| Medical information | `<MEDICAL_N>` |
| Account number | `<ACCOUNT_N>` |

**Example**: `"Alice earns $85,000 and her email is alice@corp.com"` → `"<PERSON_1> earns <SALARY_1> and her email is <EMAIL_1>"`

**Acceptance Test**: Two documents each containing "Alice" produce `<PERSON_1>` in both; counters are independent per document.

---

#### FR-SEC-004 — Redaction Logs *(Should)*
The system should store redaction logs capturing:
- `document_id`
- `chunk_id`
- `entity_type`
- `placeholder_used`
- `confidence_score`
- `timestamp`

**Acceptance Test**: After ingestion, the `redaction_logs` table contains one entry per detected entity.

---

#### FR-SEC-005 — RBAC *(Shall)*
The system shall implement Role-Based Access Control with at minimum:
- **Admin** role
- **User** role

**Acceptance Test**: API endpoint `POST /documents` returns 403 for a User-role JWT; returns 201 for an Admin-role JWT.

---

#### FR-SEC-006 — Document Management Restriction *(Shall)*
The system shall restrict document **upload** and **deletion** to Admin users only.

**Acceptance Test**: User-role attempt to `DELETE /documents/{id}` returns HTTP 403.

---

#### FR-SEC-007 — Audit Events *(Shall)*
The system shall record an audit event for each of the following actions:
- Document upload
- Document deletion
- User query submission
- LLM response generation

Each audit event shall include: `actor_id`, `action_type`, `timestamp`, `request_metadata`, `response_metadata`, `source_references`.

**Acceptance Test**: After performing all four action types, the audit log table contains one entry per action with all required fields populated.

---

#### FR-SEC-008 — Fine-Grained Access Control *(Shall)*
The system shall enforce query-level access control:
- Regular **User** role: may only receive answers derived from non-sensitive, redacted content.
- **Admin** role: full access.
- **HR/Manager** role (Phase 2 extension): configurable access to sensitive data.

**Acceptance Test**: A User query about salary data triggers a refusal response (see FR-AI-006); no placeholder values are exposed.

---

#### FR-SEC-009 — Context-Aware Placeholder Types *(Shall)*
The system shall use the full set of context-aware placeholders defined in FR-SEC-003 during redaction.

---

### 3.3 Retrieval

#### FR-RET-001 — Semantic Retrieval *(Shall)*
The system shall support vector similarity search over redacted chunks using embeddings stored in Qdrant.

**Acceptance Test**: Query `"leave policy"` returns top-K chunks semantically related to leave policy, ranked by cosine similarity.

---

#### FR-RET-002 — Keyword Search *(Shall)*
The system shall support BM25-based keyword search over redacted chunks via Elasticsearch.

**Acceptance Test**: Query `"annual leave days"` returns chunks containing those exact terms, ranked by BM25 score.

---

#### FR-RET-003 — Hybrid Retrieval *(Shall)*
The system shall combine semantic and keyword search results using Reciprocal Rank Fusion (RRF) or a comparable hybrid ranking strategy.

**Acceptance Test**: Hybrid retrieval returns higher quality results (measured by precision@5) than either method alone on a standard test query set.

---

#### FR-RET-004 — Reranking *(Should)*
The system should support optional reranking of retrieved chunks using a cross-encoder model.

**Acceptance Test**: With reranking enabled, the most-relevant chunk appears in position 1 more frequently than without reranking on a labeled evaluation set.

---

### 3.4 AI Inference (RAG)

#### FR-AI-001 — Local LLM Inference *(Shall)*
The system shall run LLM inference exclusively on customer-controlled infrastructure. No document content shall be sent to external LLM APIs.

**Acceptance Test**: Network monitoring during query processing shows no outbound connections to external LLM providers.

---

#### FR-AI-002 — RAG Pipeline *(Shall)*
The system shall implement a full RAG pipeline:
1. Receive user query
2. Retrieve top-K relevant chunks (via hybrid retrieval)
3. Construct prompt with retrieved context
4. Generate response using local LLM
5. Return response with source attribution

**Acceptance Test**: Query `"what is the overtime policy?"` returns a coherent answer with at least one source document citation.

---

#### FR-AI-003 — Source Attribution *(Shall)*
The system shall return source attribution for each answer, including:
- `document_id`
- `document_filename`
- `chunk_index`
- Relevant page/section reference when available

**Acceptance Test**: Response JSON contains a `sources` array with at least one item having `document_id` and `chunk_index`.

---

#### FR-AI-004 — Confidence Indicator *(Should)*
The system should provide a normalized confidence score (0–100%) per answer, based on query-term coverage in retrieved chunks.

**Acceptance Test**: Response JSON contains a `confidence_score` field between 0 and 100.

---

#### FR-AI-005 — Model Routing *(Should — Phase 2)*
The system should support routing between at least two LLM models based on query complexity. Routing rules TBD.

---

#### FR-AI-006 — Sensitive Query Refusal *(Shall)*
The system shall implement refusal policies for queries about redacted sensitive data:
- When a user queries about sensitive information (e.g., salary, medical records), the system shall refuse and provide a safe alternative response.
- **Default response (Strict — v0.1)**: `"This information is confidential. Please contact HR."`
- The system shall **not** return placeholder values in a manner that enables inference of original sensitive values.

**Acceptance Test**: Query `"How much does Alice earn?"` returns a refusal message; no salary placeholder or value appears in the response.

---

### 3.5 Application (Web UI)

#### FR-APP-001 — Chat Interface *(Shall)*
The system shall provide a web-based chat interface for Users to submit questions and receive LLM-generated answers with citations.

---

#### FR-APP-002 — Streaming Responses *(Should)*
The system should stream LLM responses to the UI using Server-Sent Events (SSE) or WebSockets.

---

#### FR-APP-003 — Document Manager *(Shall)*
The system shall provide a document manager view allowing:
- Listing all uploaded documents (all users)
- Deletion of documents (Admin only)

---

#### FR-APP-004 — Analytics Dashboard *(Should)*
The system should display analytics including:
- Query volume over time
- Most-referenced documents
- Redaction statistics (entity counts per type)

---

#### FR-APP-005 — Compliance View *(Should)*
The system should provide a compliance dashboard summarizing:
- PII/sensitive data removal statistics
- Recent audit events
- Redaction log overview

---

### 3.6 DevOps / Operational

#### FR-OPS-001 — Containerized Deployment *(Should)*
The system should provide Docker Compose configuration covering all services: backend API, PostgreSQL, Qdrant, Elasticsearch, and LLM runtime.

---

#### FR-OPS-002 — API Documentation *(Shall)*
The system shall provide interactive OpenAPI/Swagger documentation for all HTTP endpoints, auto-generated from code annotations.

---

#### FR-OPS-003 — Automated Tests *(Should)*
The system should include automated unit and integration tests covering:
- Document ingestion pipeline
- PII redaction correctness
- Retrieval relevance
- Authorization enforcement

---

#### FR-OPS-004 — Structured Logging *(Shall)*
The system shall emit structured (JSON) logs for all errors and performance-critical operations including latency measurements.

---

## 4. Non-Functional Requirements

### 4.1 Security and Privacy

| ID | Priority | Requirement |
|---|---|---|
| NFR-SEC-001 | Shall | Redact PII before any indexing or retrieval operation. |
| NFR-SEC-002 | Shall | Encrypt all data in transit using TLS 1.3+. Encrypt redaction logs at rest using PostgreSQL pgcrypto. Use Qdrant AES-256 encryption for vector data at rest. |
| NFR-SEC-003 | Shall | Enforce RBAC on all API endpoints; unauthorized requests return HTTP 401 or 403. |
| NFR-SEC-004 | Should | Implement privacy-preserving output filtering to prevent LLM from regenerating or inferring sensitive values. |

### 4.2 Compliance and Auditability

| ID | Priority | Requirement |
|---|---|---|
| NFR-COM-001 | Shall | Generate immutable, timestamped audit records for all security-relevant actions. |
| NFR-COM-002 | Should | Support configurable retention policies for audit logs (recommended: 7 years per GDPR baseline) and documents (recommended: 3 years). |

### 4.3 Performance and Scalability

| ID | Priority | Target |
|---|---|---|
| NFR-PERF-001 | Should | Semantic retrieval < 500 ms; keyword search < 300 ms; LLM inference < 2 s; end-to-end query < 3 s (p95). |
| NFR-PERF-002 | Should | Support ≥ 10,000 documents on a single instance. Indexing throughput ≥ 10 MB/s (streaming parser). |

### 4.4 Reliability and Operability

| ID | Priority | Requirement |
|---|---|---|
| NFR-REL-001 | Should | Expose `/health` and `/ready` endpoints for all services. |
| NFR-REL-002 | Should | Monitor and alert on error rate spikes and latency degradation. |

### 4.5 Deployment

| ID | Priority | Requirement |
|---|---|---|
| NFR-DEP-001 | Shall | Deployable on customer-controlled infrastructure with no dependency on public cloud for core functionality. |
| NFR-DEP-002 | Should | Provide Docker Compose (v0.1) and Kubernetes manifests (Phase 2) for portability. |

---

## 5. External Interface Requirements

### 5.1 User Interfaces

- Web browser UI (React SPA)
- Responsive design for desktop use
- Accessible (WCAG 2.1 AA compliance — Phase 2)

### 5.2 Hardware Interfaces

- None (software-only system)

### 5.3 Software Interfaces

| Interface | Protocol | Direction | Notes |
|---|---|---|---|
| Web UI ↔ Backend API | HTTPS (REST) | Bidirectional | JWT auth header |
| Backend ↔ PostgreSQL | TCP (libpq) | Backend → DB | Standard PostgreSQL wire protocol |
| Backend ↔ Qdrant | HTTPS/gRPC | Backend → VectorDB | Qdrant REST or gRPC client |
| Backend ↔ Elasticsearch | HTTPS | Backend → ES | Elasticsearch Python client |
| Backend ↔ LLM Runtime | HTTP | Backend → LLM | Ollama REST API |
| Backend ↔ Identity Provider | OIDC/OAuth2 | Backend → IdP | JWT validation (TBD) |

### 5.4 Communication Interfaces

- All external HTTP communication uses TLS 1.3+
- Internal service-to-service communication within Docker network may use HTTP (private network assumed)

---

## 6. Data Requirements

### 6.1 Core Data Entities

| Entity | Key Attributes |
|---|---|
| `User` | `id`, `email`, `role`, `created_at`, `is_active` |
| `Document` | `id`, `filename`, `file_size`, `upload_timestamp`, `uploader_id`, `tags`, `status` |
| `Chunk` | `id`, `document_id`, `chunk_index`, `text_redacted`, `page_number`, `section`, `char_start`, `char_end` |
| `RedactionLog` | `id`, `document_id`, `chunk_id`, `entity_type`, `placeholder`, `confidence_score`, `detected_at` |
| `AuditEvent` | `id`, `actor_id`, `action_type`, `timestamp`, `request_metadata` (JSON), `response_metadata` (JSON), `source_refs` (JSON) |
| `VectorRecord` | Stored in Qdrant: `chunk_id`, `embedding` (float[]), `metadata` |
| `ESDocument` | Stored in Elasticsearch: `chunk_id`, `text_redacted`, `document_id`, `metadata` |

### 6.2 Data Retention (Recommended)

| Data Type | Recommended Retention |
|---|---|
| Documents + Chunks | 3 years |
| Redaction Logs | 3 years (linked to document lifecycle) |
| Audit Logs | 7 years (GDPR compliance baseline) |

---

## 7. System Acceptance Criteria

| ID | Criterion |
|---|---|
| AC-001 | Uploading a supported document results in chunks stored **only after** PII/sensitive data redaction. |
| AC-002 | A query returns a coherent, grounded answer with citations to source document(s). |
| AC-003 | Audit logs capture actor identity, action type, timestamp, and source references for all security-relevant events. |
| AC-004 | A User-role account cannot upload or delete documents; an Admin-role account can. |
| AC-005 | The system processes queries and generates answers without sending document content to public LLM services. |
| AC-006 | A query about sensitive data (salary, medical) triggers a refusal response — no sensitive values or useful placeholders are returned. |
| AC-007 | End-to-end query latency (p95) is under 3 seconds for queries against a 1,000-document corpus. |

---

## 8. Open Issues and Decisions Needed

| # | Issue | Recommended Decision | Status |
|---|---|---|---|
| OI-001 | Confirm complete list of sensitive entity types to redact | Use list in FR-SEC-001; confirm with DPO | Open |
| OI-002 | Sensitive query response strategy (Strict/Partial/Delayed) | **Strict** for v0.1 | Recommended |
| OI-003 | Placeholder scoping: per-document vs. global | **Per-document** to minimize cross-doc inference | Recommended |
| OI-004 | OIDC identity provider selection | Defer to implementation; support JWT for v0.1 | Deferred |
| OI-005 | Audit log retention policy | 7 years (documents: 3 years) | Recommended |
