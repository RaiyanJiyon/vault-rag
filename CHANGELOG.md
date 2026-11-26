# Changelog

All notable changes to **VaultRAG** are documented in this file.

## [0.1.0] - 2026-11-26

### Added
- **Foundation & Infrastructure**: Docker Compose stack (PostgreSQL 16, Qdrant v1.16, Elasticsearch 8.14, Ollama) and Alembic database migrations.
- **Authentication & RBAC**: JWT authentication (`/api/v1/auth/login`), bcrypt password hashing, and role-based access control (`admin`, `hr_manager`, `user`).
- **Document Ingestion & Validation**: Multi-format extractors (PDF, DOCX, TXT), 3-layer file validation (extension, magic bytes, size limit), and sliding-window chunking.
- **Zero-Leakage PII Redaction & Dual Indexing**: Microsoft Presidio + custom high-confidence recognizers (`<TYPE_N>` placeholders), Qdrant semantic vectors (`all-MiniLM-L6-v2`), and Elasticsearch BM25 keyword indexing.
- **Hybrid RAG & Streaming**: Reciprocal Rank Fusion (RRF) retrieval, grounded prompt assembly, Ollama streaming SSE (`/api/v1/query/stream`), term-coverage confidence scoring, and strict sensitive-query refusal guardrails.
- **Enterprise Web UI**: React 19 + TypeScript + Tailwind dark-theme UI with AI Chat, Document Management, User Management (`/admin/users`), and Compliance Audit Trail (`/admin/audit`).
- **Security & Compliance**: Immutable audit event logging (`audit_events`), compliance/analytics endpoints, OWASP security headers middleware, and strict CORS controls.
