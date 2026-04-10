# VaultRAG — Requirements Analysis (SDLC Step 1)

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — Requirements Analysis |
| SDLC Phase | Step 1 — Requirements Analysis |
| Version | 0.1 |
| Status | Draft |
| Date | 2026-04-09 |
| Owner | Raiyan Jiyon |

### Revision History

| Version | Date | Author | Notes |
|---|---|---|---|
| 0.1 | 2026-04-09 | Raiyan | Initial draft, security and redaction architecture finalized |

### Approvals

| Name/Role | Approval Status | Date |
|---|---|---|
| Raiyan Jiyon (Owner/Author) | Approved | 2026-04-10 |

## 1. Purpose

Define the business problem, scope, stakeholders, and requirements for VaultRAG: a secure Retrieval-Augmented Generation (RAG) system designed for environments with sensitive data (e.g., a European bank subject to GDPR).

## 2. Background / Problem Statement

Organizations with large internal document repositories (e.g., 50,000 documents containing PII and trade secrets) face a “corporate data paradox”:

- Employees want to use LLMs to summarize and answer questions.
- Using public LLMs risks data leaving the private network and potentially being used for training.
- This creates security, confidentiality, and regulatory (GDPR) exposure, leading many organizations to ban or heavily limit AI usage.

## 3. Business Goals and Success Criteria

### 3.1 Business Goals

- Enable safe internal AI-assisted Q&A over corporate documents.
- Prevent sensitive data exposure via ingestion, storage, and model responses.
- Provide enterprise controls (RBAC, auditability) to support compliance and governance.

### 3.2 Success Criteria (Measurable)

- Sensitive data is redacted prior to storage and retrieval.
- The LLM inference runs on customer-controlled infrastructure (no external data egress required for inference).
- Every user query and system response is auditable with user identity, time, and sources.

## 4. Scope

### 4.1 In Scope

- Document ingestion (upload), parsing, chunking, and metadata management.
- PII detection and redaction before storage.
- Retrieval system (vector search, keyword search, hybrid ranking, optional reranking).
- Local/controlled LLM inference with RAG prompting.
- User-facing web application for chat and document management.
- Admin-facing dashboards for audit/compliance/analytics.
- Basic production readiness (containerization, logging, API docs, testing).

### 4.2 Out of Scope (for this phase)

- Fine-grained data-loss-prevention (DLP) beyond PII redaction (unless specified later).
- Formal, mathematically provable differential privacy guarantees (requires dedicated design, threat model, and parameterization).
- External sharing of documents or cross-tenant hosting.

## 5. Stakeholders and Users

### 5.1 Stakeholders

- Business Owner / Product Owner
- Security Team / CISO office
- Compliance / Data Protection Officer (DPO)
- IT Operations / Platform Engineering
- End Users (employees)

### 5.2 User Roles

- Admin: manages users/roles, uploads and manages documents, views audit/compliance dashboards.
- User: queries documents through chat and views citations/sources.

## 6. Assumptions, Dependencies, and Constraints

### 6.1 Assumptions

- Documents may contain PII and confidential business information.
- The system runs inside a private network or controlled cloud environment.
- Users authenticate through an agreed identity mechanism (JWT/OIDC integration to be finalized).

### 6.2 Dependencies

- PII detection library/service availability (e.g., Microsoft Presidio).
- Vector database availability (e.g., ChromaDB or Qdrant).
- Keyword/full-text search engine availability (Elasticsearch for indexing and BM25-style ranking).
- LLM runtime availability on controlled infrastructure (e.g., Ollama or vLLM).

### 6.3 Constraints

- No document content should be sent to public LLM providers during ingestion, storage, retrieval, or inference (unless explicitly approved and documented).
- All security-relevant actions must be auditable.

## 7. Functional Requirements

The keywords “shall” and “should” are used as follows:

- **Shall**: mandatory requirement for the system.
- **Should**: preferred requirement, may be deferred if necessary.

### 7.1 Ingestion and Preprocessing

- **FR-ING-001 (Shall)**: The system shall allow authenticated Admin users to upload documents in PDF, DOCX, and TXT formats.
- **FR-ING-002 (Shall)**: The system shall validate file type and enforce a maximum file size limit of 50 MB per document for v0.1 (may be expanded in future releases).
- **FR-ING-003 (Shall)**: The system shall parse uploaded documents into extractable text.
- **FR-ING-004 (Shall)**: The system shall chunk parsed text into retrievable segments and preserve chunk metadata (document id, source location such as page/section when available).
- **FR-ING-005 (Shall)**: The system shall store document-level metadata including upload date/time and optional tags (e.g., department, document type).

### 7.2 Privacy and Security (Core)

- **FR-SEC-001 (Shall)**: The system shall detect both:
  (a) Personally Identifiable Information (PII): names, emails, phone numbers, addresses, ID numbers, social security numbers
  (b) Sensitive Business Data: salary amounts, compensation packages, medical/health information, account numbers, contract values, performance ratings, disciplinary records
- **FR-SEC-002 (Shall)**: The system shall redact detected PII and sensitive business data prior to storing chunks in any retrieval index.
- **FR-SEC-003 (Shall)**: The system shall replace redacted entities with deterministic placeholders (e.g., `<PERSON_1>`, `<EMAIL_1>`) scoped per document (scoping rules TBD).
- **FR-SEC-004 (Should)**: The system should store redaction logs capturing entity type, confidence score, timestamp, and affected document/chunk identifiers.
- **FR-SEC-005 (Shall)**: The system shall implement RBAC with at least two roles: Admin and User.
- **FR-SEC-006 (Shall)**: The system shall restrict document upload and deletion to Admin users.
- **FR-SEC-007 (Shall)**: The system shall record an audit event for uploads, deletions, queries, and response generation.
- **FR-SEC-008 (Shall)**: The system shall implement fine-grained access control for sensitive data:
  (a) Regular Users can query only non-sensitive, redacted information
  (b) HR/Manager roles (future extension) can query sensitive data if configured
  (c) Admin role has full access
- **FR-SEC-009 (Shall)**: The system shall use context-aware placeholders: `<PERSON_N>`, `<EMAIL_N>`, `<SALARY_N>`, `<PHONE_N>`, `<ADDRESS_N>` for sensitive data redaction.

### 7.3 Retrieval

- **FR-RET-001 (Shall)**: The system shall support semantic retrieval via vector search over redacted chunks.
- **FR-RET-002 (Shall)**: The system shall support keyword search (BM25 or equivalent, via Elasticsearch) over redacted chunks.
- **FR-RET-003 (Shall)**: The system shall support hybrid retrieval by combining semantic and keyword results with intelligent ranking.
- **FR-RET-004 (Should)**: The system should support reranking retrieved chunks using a cross-encoder or equivalent reranker.

### 7.4 AI Inference (RAG)

- **FR-AI-001 (Shall)**: The system shall run LLM inference on customer-controlled infrastructure.
- **FR-AI-002 (Shall)**: The system shall implement a RAG pipeline: retrieve relevant chunks, inject them into the prompt, and generate an answer.
- **FR-AI-003 (Shall)**: The system shall return source attribution for each answer (document identifiers and chunk references).
- **FR-AI-004 (Should)**: The system should provide an answer confidence indicator (e.g., percentage of query terms found in retrieved chunks, normalized to 0-100%).
- **FR-AI-005 (Should)**: The system should support model routing between at least two models based on query complexity (routing rules TBD).
- **FR-AI-006 (Shall)**: The system shall implement refusal policies for queries about redacted sensitive data:
  (a) When user queries redacted sensitive data (e.g., salary), AI shall refuse and respond with safe alternative
  (b) Example: Query "How much does Alice earn?" → Response "Salary information is confidential. Please contact HR."
  (c) AI shall not return placeholders in ways that enable user inference of original values

### 7.5 Application (Web UI)

- **FR-APP-001 (Shall)**: The system shall provide a chat interface for Users to submit questions and receive answers.
- **FR-APP-002 (Should)**: The system should stream LLM responses to the UI (SSE or WebSockets).
- **FR-APP-003 (Shall)**: The system shall provide a document manager view to list uploaded documents and allow Admin deletion.
- **FR-APP-004 (Should)**: The system should provide analytics showing query volume, most-referenced documents, and redaction statistics.
- **FR-APP-005 (Should)**: The system should provide a compliance view summarizing PII removal and audit events.

### 7.6 DevOps / Operational Features

- **FR-OPS-001 (Should)**: The system should provide a Dockerized deployment for the backend, database, vector database, and LLM runtime.
- **FR-OPS-002 (Shall)**: The system shall provide API documentation (e.g., OpenAPI/Swagger for HTTP endpoints).
- **FR-OPS-003 (Should)**: The system should include automated unit tests for key components (ingestion, redaction, retrieval, and authorization).
- **FR-OPS-004 (Shall)**: The system shall include structured logging for errors and latency.

## 8. Non-Functional Requirements

### 8.1 Security and Privacy

- **NFR-SEC-001 (Shall)**: The system shall minimize sensitive data exposure by redacting PII before any indexing or retrieval.
- **NFR-SEC-002 (Shall)**: The system shall encrypt data in transit using TLS 1.3 or newer. At-rest encryption: PostgreSQL pgcrypto for redaction logs; vector DB native encryption if available (Qdrant supports AES-256). TLS client certificate setup deferred to Phase 2 if mutual authentication required.
- **NFR-SEC-003 (Shall)**: The system shall prevent unauthorized access to documents, chunks, and audit logs based on RBAC.
- **NFR-SEC-004 (Should)**: The system should implement privacy-preserving response controls (e.g., avoid regenerating sensitive strings, refuse unsafe outputs, or apply additional filtering).

### 8.2 Compliance and Auditability

- **NFR-COM-001 (Shall)**: The system shall generate an auditable record for security-relevant actions (upload, delete, query, response generation).
- **NFR-COM-002 (Should)**: The system should support retention policies for audit logs and documents (policy values TBD).

### 8.3 Performance and Scalability

- **NFR-PERF-001 (Should)**: The system should support interactive latency targets: semantic retrieval < 500ms, keyword search < 300ms, LLM inference < 2 seconds (end-to-end query to response < 3 seconds for typical queries).
- **NFR-PERF-002 (Should)**: The system should support scaling to at least 10,000 documents on a single deployed instance. Indexing throughput target: 10 MB/sec (streaming parser). Vector/keyword indexes support this scale with standard 8GB+ storage allocation.

### 8.4 Reliability and Operability

- **NFR-REL-001 (Should)**: The system should provide health endpoints and basic service readiness checks.
- **NFR-REL-002 (Should)**: The system should support monitoring of errors and latency.

### 8.5 Deployment and Operational Assumptions

- **NFR-DEP-001 (Shall)**: The system shall be deployable on customer-controlled infrastructure (on-premise, private cloud, or hybrid). No dependency on public cloud services for core functionality.
- **NFR-DEP-002 (Should)**: The system should provide containerized deployment (Docker Compose or Kubernetes manifests) for portability across environments.

## 9. Data Requirements

### 9.1 Core Data Entities (Logical)

- Document: id, filename, upload timestamp, uploader, tags/metadata
- Chunk: id, document id, text (redacted), source location metadata
- RedactionLog (optional): document id, chunk id, entity type, placeholder, confidence, timestamp
- AuditEvent: actor id, action type, timestamp, request metadata, response metadata, referenced sources

### 9.2 Data Storage (Implementation Options)

- Relational database (e.g., PostgreSQL) for metadata, users, roles, audit logs
- Vector database (e.g., ChromaDB/Qdrant) for embeddings and semantic retrieval
- Keyword/full-text search index (Elasticsearch) for keyword-based retrieval and BM25 ranking

## 10. External Interfaces

- Web UI to Backend API (HTTP)
- Backend to Vector DB / Keyword Index
- Backend to Local LLM runtime (HTTP/gRPC depending on implementation)
- Identity provider integration (TBD)

## 11. Acceptance Criteria (System-Level)

- Uploading a supported document results in chunks that are stored only after PII redaction.
- Queries return answers with citations to stored sources.
- Audit logs capture who queried what and when, including references to sources used.
- A User cannot upload or delete documents; an Admin can.
- The system can run without sending document content to public LLM services for inference.

## 12. Risks and Mitigations

- **Risk**: PII detector false negatives could leak sensitive data. **Mitigation**: configurable thresholds, layered detectors, and log review.
- **Risk**: “Differential Privacy” is underspecified and may be interpreted incorrectly. **Mitigation**: define a formal threat model and privacy budget parameters before claiming DP guarantees.
- **Risk**: Model hallucinations could create misleading outputs. **Mitigation**: strong citations, refusal policies, and confidence indicators.

## 13. Open Questions

### 13.1 Phase 1 (Must Resolve Before Design Phase)

- **Redaction entity scope**: Confirm all sensitive business data types to redact. Current list: name, email, phone, address, ID, SSN, salary, compensation, medical info, account#, contract values, performance ratings, disciplinary records. Any additions?
- **Response strategy for sensitive queries**: Select one:
  - (a) **Strict**: "This information is confidential. Contact HR."
  - (b) **Partial**: "This employee works in [Department]. Contact HR for salary details."
  - (c) **Delayed**: "Please authorize this request with your manager."
  Recommended: (a) Strict for v0.1, upgrade to (b) or (c) in Phase 2.
- **Placeholder scoping**: Per-document (counter resets per upload) or global (consistent across all documents)? Recommended: per-document to minimize cross-document inference risks.

### 13.2 Phase 2 and Beyond (Deferred)

- What retention policy applies to documents, chunks, redaction logs, and audit logs? (Recommend: 3 years documents, 7 years audit logs per GDPR baseline)
- Should placeholder mapping be reversible for authorized users? (Future Admin audit feature)
- Can authorized HR/Manager users see unredacted salary and sensitive data? (Future RBAC extension)
- Should the system have a dedicated "Data Classification" policy (Confidential/Internal/Public)? (Deferred to Phase 2 with simpler v0.1 approach)
- Model routing rules based on query complexity? (Defer to v0.2, start with single model)

## 14. Glossary

- **PII (Personally Identifiable Information)**: Data that directly identifies an individual. Includes: names, email addresses, phone numbers, postal addresses, identification numbers (driver license, passport, SSN), date of birth.
- **Sensitive Business Data**: Information beyond PII that poses competitive, financial, or privacy risk if disclosed. Includes: salary/compensation, medical/health info, account numbers, contract values, performance ratings, disciplinary records. Treated equivalently to PII in redaction policies.
- **RAG (Retrieval-Augmented Generation)**: Two-step LLM technique: (1) retrieve relevant documents/chunks from a knowledge base, (2) inject those chunks into an LLM prompt to generate a grounded answer. Enables fact-based responses with source attribution.
- **LLM (Large Language Model)**: Neural network trained on massive text corpora; generates coherent text given a prompt. Subject to hallucinations (confident-sounding but false outputs).
- **RBAC (Role-Based Access Control)**: Authorization model where users are assigned roles (e.g., Admin, User); system permissions derive from role membership, not individual decisions.
- **BM25**: Probabilistic keyword ranking function used in full-text search. Scores documents by term frequency (TF) and inverse document frequency (IDF). Example: query "vacation days" ranks documents containing "vacation" higher than those with only "days".
- **Redaction**: Replacing sensitive text with deterministic placeholders before storage. Example: "Alice earns $85,000" → "<PERSON_1> earns <SALARY_1>". Prevents sensitive data exposure while preserving document context.
- **Placeholder**: Deterministic marker replacing redacted entities. Format: `<ENTITY_TYPE_N>` (e.g., `<PERSON_1>`, `<SALARY_2>`). Scoped per document (counter resets per upload).
- **SSE (Server-Sent Events)**: HTTP protocol for real-time server-to-client messaging. Enables streaming LLM responses character-by-character instead of waiting for completion.
- **OIDC (OpenID Connect)**: OAuth 2.0 extension for authentication. Enables user login via corporate identity provider (Azure AD, Okta, etc.) instead of custom credential management.
- **TLS (Transport Layer Security)**: Encryption protocol for data in transit (HTTPS). v0.1 uses TLS 1.3 or newer; prevents eavesdropping on network traffic.
- **Audit Trail / Audit Log**: Immutable record of security-relevant actions (upload, delete, query, response generation). Includes: actor identity, action type, timestamp, affected resources, response metadata. Required for compliance and forensics.

## Appendix A — High-Level Architecture (Conceptual)

```
User → Web UI
        ↓
    Backend API
        ↓
  PII Detection/Redaction
        ↓
 Vector DB + Elasticsearch (Keyword Index)
        ↓
 Local LLM Runtime
        ↓
Answer + Sources + Audit Event
``` 
