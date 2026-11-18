# VaultRAG — Coding Standards

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — Coding Standards |
| SDLC Phase | Step 4 — Planning |
| Version | 1.0 |
| Status | Active |
| Date | 2026-11-06 |
| Owner | Raiyan Jiyon |

---

## 1. Overview

This document defines the coding standards, conventions, and best practices for the VaultRAG project. All contributors must follow these standards. Automated enforcement is applied via pre-commit hooks and CI checks.

**Philosophy**: Code is read far more than it is written. Prioritize clarity, correctness, and security over cleverness.

---

## 2. Repository Structure

```
vault-rag-core/
├── backend/                    # FastAPI backend
│   ├── app/
│   │   ├── api/                # Route handlers (thin; delegate to services)
│   │   │   ├── v1/
│   │   │   │   ├── auth.py
│   │   │   │   ├── documents.py
│   │   │   │   ├── query.py
│   │   │   │   └── admin.py
│   │   ├── core/               # Configuration, security utilities
│   │   │   ├── config.py
│   │   │   ├── security.py
│   │   │   └── dependencies.py
│   │   ├── models/             # SQLAlchemy ORM models
│   │   ├── schemas/            # Pydantic request/response schemas
│   │   ├── services/           # Business logic
│   │   │   ├── ingestion.py
│   │   │   ├── redaction.py
│   │   │   ├── retrieval.py
│   │   │   ├── rag.py
│   │   │   └── audit.py
│   │   ├── repositories/       # Data access layer (DB queries)
│   │   └── main.py
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   └── conftest.py
│   ├── migrations/             # Alembic migrations
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/                   # React SPA
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/           # API client functions
│   │   ├── hooks/
│   │   ├── stores/             # State management
│   │   └── types/
│   ├── tests/
│   ├── package.json
│   └── Dockerfile
├── docs/                       # All project documentation
├── deploy/                     # Docker Compose, K8s manifests
│   ├── docker-compose.yml
│   ├── docker-compose.override.yml  # Local dev overrides
│   └── .env.example
└── .github/
    └── workflows/
        ├── ci.yml
        └── release.yml
```

---

## 3. Python Standards (Backend)

### 3.1 Language Version and Runtime

- **Python version**: 3.11 or higher
- **Package manager**: `uv` (preferred) or `poetry`
- **Virtual environment**: Always use an isolated environment; never use system Python

### 3.2 Code Style and Formatting

| Tool | Purpose | Configuration |
|---|---|---|
| **Black** | Code formatter (non-negotiable) | `line-length = 100` |
| **Ruff** | Linter (replaces flake8, isort, pydocstyle) | See `pyproject.toml` |
| **mypy** | Static type checker | `strict = true` |

```toml
# pyproject.toml excerpt
[tool.black]
line-length = 100
target-version = ["py311"]

[tool.ruff]
line-length = 100
select = ["E", "F", "I", "N", "UP", "S", "B", "ANN", "PL"]
ignore = ["ANN101", "ANN102"]

[tool.mypy]
python_version = "3.11"
strict = true
ignore_missing_imports = true
```

### 3.3 Type Annotations

**All functions must have complete type annotations**:

```python
# ✅ Correct
async def get_document(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> DocumentResponse: ...


# ❌ Wrong — no annotations
async def get_document(document_id, db): ...
```

- Use `Optional[X]` or `X | None` (prefer `X | None` for Python 3.10+).
- Use `list[T]`, `dict[K, V]` (lowercase) over `List[T]`, `Dict[K, V]`.
- Avoid `Any` — use specific types or generics.

### 3.4 Naming Conventions

| Construct | Convention | Example |
|---|---|---|
| Modules | `snake_case` | `redaction_service.py` |
| Classes | `PascalCase` | `RedactionService` |
| Functions | `snake_case` | `detect_pii_entities()` |
| Variables | `snake_case` | `chunk_text` |
| Constants | `UPPER_SNAKE_CASE` | `MAX_FILE_SIZE_BYTES` |
| Private methods | `_leading_underscore` | `_build_prompt()` |
| Type aliases | `PascalCase` | `EntityMap = dict[str, list[str]]` |

### 3.5 Docstrings

Use Google-style docstrings for all public functions, classes, and modules:

```python
def detect_entities(
    text: str,
    confidence_threshold: float = 0.80,
) -> list[RecognizerResult]:
    """Detect PII and sensitive business entities in text.

    Args:
        text: The raw input text to analyze.
        confidence_threshold: Minimum confidence score for a detection
            to be included. Defaults to 0.80.

    Returns:
        A list of RecognizerResult objects, each representing a detected
        entity with its type, span, and confidence score.

    Raises:
        PresidioAnalysisError: If the Presidio engine fails to initialize
            or process the input.
    """
```

- All public API functions in `services/` and `api/` must have docstrings.
- Module-level docstrings describe the module's responsibility.

### 3.6 Async Patterns

- **All I/O operations must be async**: database queries, HTTP calls, file I/O.
- Use `async with` for resource management.
- Never use `time.sleep()` — use `asyncio.sleep()`.
- Use `asyncio.gather()` for concurrent independent operations:

```python
# ✅ Parallel retrieval
vector_results, keyword_results = await asyncio.gather(
    retrieval_service.semantic_search(query_embedding, top_k=20),
    retrieval_service.keyword_search(query_text, top_k=20),
)

# ❌ Sequential (slower)
vector_results = await retrieval_service.semantic_search(query_embedding)
keyword_results = await retrieval_service.keyword_search(query_text)
```

### 3.7 Error Handling

- Never use bare `except:` — always catch specific exception types.
- Use custom exception classes in `app/core/exceptions.py`.
- FastAPI exception handlers translate domain exceptions to HTTP responses.
- Log all unexpected exceptions at `ERROR` level with full traceback.

```python
# ✅ Correct
try:
    result = await db.execute(stmt)
except SQLAlchemyError as exc:
    logger.error("Database query failed", error=str(exc), exc_info=True)
    raise DatabaseError("Failed to retrieve document") from exc

# ❌ Wrong
try:
    result = await db.execute(stmt)
except:
    pass
```

### 3.8 Security Rules (Critical)

> **Violations of these rules are blocking PR failures.**

1. **Never log PII or sensitive data**. Log placeholders, IDs, or truncated values only.
2. **Never store raw text** (pre-redaction) to any persistent storage.
3. **Never hardcode secrets** (API keys, passwords, JWT secrets) in code — use environment variables.
4. **Always validate input** at the API boundary using Pydantic schemas.
5. **Always check authorization** before accessing resources — use FastAPI dependencies.
6. **SQL queries must use parameterized statements** — never string-format SQL.
7. **File uploads must be validated** by MIME type AND extension AND file content (magic bytes).

```python
# ✅ Secure logging
logger.info(
    "Processing document", document_id=str(document.id), chunk_count=len(chunks)
)

# ❌ Insecure — logs raw text that may contain PII
logger.info("Processing chunk", text=chunk.raw_text)
```

### 3.9 Dependency Injection Pattern

Use FastAPI's `Depends()` system for all shared resources:

```python
# dependencies.py
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User: ...


async def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user
```

### 3.10 Configuration

All configuration must be managed via `Pydantic BaseSettings`:

```python
class Settings(BaseSettings):
    database_url: PostgresDsn
    jwt_secret_key: SecretStr
    qdrant_host: str = "qdrant"
    qdrant_port: int = 6333
    max_file_size_bytes: int = 52_428_800  # 50 MB

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
```

---

## 4. TypeScript / React Standards (Frontend)

### 4.1 Language and Tooling

| Tool | Purpose |
|---|---|
| TypeScript 5+ | All code must be typed |
| React 18 | UI library |
| Vite 5 | Build tool |
| Tailwind CSS | Styling |
| ESLint + Prettier | Linting and formatting |
| Vitest + RTL | Testing |

### 4.2 TypeScript Rules

- **Strict mode enabled** (`"strict": true` in `tsconfig.json`)
- No `any` — use `unknown` with type guards when type is unknown
- Prefer `interface` over `type` for object shapes; use `type` for unions/aliases
- Explicit return types on all exported functions and hooks

```typescript
// ✅ Correct
interface QueryResponse {
  queryId: string;
  answer: string;
  confidenceScore: number | null;
  isRefusal: boolean;
  sources: SourceReference[];
}

async function submitQuery(query: string): Promise<QueryResponse> {
  // ...
}

// ❌ Wrong
async function submitQuery(query: any): Promise<any> {
  // ...
}
```

### 4.3 Component Conventions

- **Function components only** — no class components
- One component per file; file name matches component name
- Use named exports (not default exports) for components

```typescript
// ✅ Named export
export function ChatInput({ onSubmit }: ChatInputProps): JSX.Element {
  // ...
}

// File: ChatInput.tsx
```

### 4.4 Naming Conventions

| Construct | Convention | Example |
|---|---|---|
| Components | `PascalCase` | `DocumentManager` |
| Hooks | `use` prefix + camelCase | `useQueryStream` |
| Files (components) | `PascalCase.tsx` | `ChatInput.tsx` |
| Files (utils/services) | `camelCase.ts` | `apiClient.ts` |
| Variables/functions | `camelCase` | `handleSubmit` |
| Constants | `UPPER_SNAKE_CASE` | `MAX_QUERY_LENGTH` |
| Types/Interfaces | `PascalCase` | `DocumentResponse` |

### 4.5 State Management

- Local state: `useState`, `useReducer` for component-local state
- Global state: Zustand (lightweight; no boilerplate)
- Server state: TanStack Query (caching, loading states, refetching)
- Never store JWT or sensitive data in `localStorage` — use `httpOnly` cookies or in-memory state

### 4.6 API Client Pattern

Centralize all API calls in `src/services/`:

```typescript
// services/documents.ts
import { apiClient } from './apiClient';

export async function uploadDocument(
  file: File,
  tags: Record<string, string>,
): Promise<DocumentResponse> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('tags', JSON.stringify(tags));
  return apiClient.post<DocumentResponse>('/documents', formData);
}
```

---

## 5. Git Conventions

### 5.1 Branch Strategy

```
main              ← Production-ready, tagged releases
├── develop       ← Integration branch; all PRs merge here
│   ├── feat/s1-jwt-auth
│   ├── feat/s2-chunking
│   ├── fix/redaction-false-negative
│   └── chore/update-dependencies
```

### 5.2 Branch Naming

| Type | Pattern | Example |
|---|---|---|
| Feature | `feat/sprint-description` | `feat/s3-presidio-integration` |
| Bug Fix | `fix/short-description` | `fix/qdrant-timeout` |
| Docs | `docs/description` | `docs/api-spec-update` |
| Chore | `chore/description` | `chore/update-ruff-config` |
| Hotfix | `hotfix/description` | `hotfix/pii-leak-critical` |

### 5.3 Commit Message Format

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <short description>

[optional body]

[optional footer(s)]
```

**Types**: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `perf`, `security`

**Examples**:
```
feat(redaction): integrate Presidio custom salary recognizer

Adds PatternRecognizer for salary amounts (USD, EUR) using
configurable regex patterns. Confidence threshold set to 0.85.

Closes #42

---

fix(auth): return 403 instead of 500 on role check failure

Previously, the RBAC middleware raised an unhandled AttributeError
when the role field was missing from the JWT claims.

---

security(ingestion): validate file magic bytes before accepting upload

Previously only MIME type header and extension were checked.
Now reads first 8 bytes to verify file signature matches declared type.
```

### 5.4 Pull Request Rules

- PRs must target `develop` (not `main`)
- PR title must follow the same Conventional Commits format
- PR description must include:
  - What was changed
  - Why it was changed
  - How to test it
- CI must be green before merging
- Self-review is required; peer review required when contributors join

---

## 6. Testing Standards

### 6.1 Test Organization

```
backend/tests/
├── unit/                   # Fast, no I/O, test one function/class
│   ├── test_redaction.py
│   ├── test_chunking.py
│   └── test_rrf_fusion.py
├── integration/            # Test multiple components together (DB, ES, Qdrant)
│   ├── test_ingestion_pipeline.py
│   ├── test_query_pipeline.py
│   └── test_auth_rbac.py
└── conftest.py             # Fixtures: test DB, mock LLM, etc.
```

### 6.2 Coverage Requirements

| Module | Minimum Coverage |
|---|---|
| `services/redaction.py` | 90% |
| `services/ingestion.py` | 85% |
| `services/retrieval.py` | 85% |
| `services/rag.py` | 80% |
| `api/v1/*.py` | 80% |
| `core/security.py` | 95% |
| Overall project | 80% |

### 6.3 Test Naming Convention

```python
def test_<function_name>_<scenario>_<expected_outcome>():
    ...

# Examples:
def test_detect_entities_with_salary_text_returns_salary_entity(): ...
def test_upload_document_as_user_returns_403(): ...
def test_rrf_fusion_combines_ranked_lists_correctly(): ...
```

### 6.4 Key Test Categories

#### Redaction Tests (Critical)

```python
@pytest.mark.parametrize(
    "text,expected_placeholder",
    [
        ("Alice earns $85,000", "<SALARY_1>"),
        ("Contact bob@example.com", "<EMAIL_1>"),
        ("Call John at 555-123-4567", "<PHONE_1>"),
    ],
)
def test_redact_entity_produces_correct_placeholder(text, expected_placeholder):
    result = redact_text(text)
    assert expected_placeholder in result.redacted_text
```

#### Authorization Tests (Critical)

```python
async def test_user_cannot_upload_document(client: AsyncClient, user_token: str):
    response = await client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {user_token}"},
        files={"file": ("test.pdf", b"content", "application/pdf")},
    )
    assert response.status_code == 403


async def test_admin_can_upload_document(client: AsyncClient, admin_token: str):
    response = await client.post(...)
    assert response.status_code == 201
```

#### PII Non-Storage Tests (Critical)

```python
async def test_no_pii_stored_in_elasticsearch_after_ingestion(
    es_client: AsyncElasticsearch,
    test_document_with_pii: Document,
):
    results = await es_client.search(
        index="vaultrag_chunks",
        body={"query": {"match": {"text_redacted": "alice@company.com"}}},
    )
    assert results["hits"]["total"]["value"] == 0
```

---

## 7. Code Review Checklist

Before approving any PR, verify:

**Security**:
- [ ] No PII or sensitive data logged
- [ ] No secrets hardcoded
- [ ] File uploads validated (MIME + extension + magic bytes)
- [ ] All endpoints require appropriate auth/role
- [ ] No raw text stored before redaction

**Code Quality**:
- [ ] All functions have type annotations
- [ ] Public functions have docstrings
- [ ] No bare `except:` clauses
- [ ] No `# type: ignore` without explanation
- [ ] No dead/commented-out code

**Tests**:
- [ ] New behavior has unit tests
- [ ] New API endpoints have integration tests
- [ ] Security-critical paths (redaction, auth) have specific tests

**Documentation**:
- [ ] README updated if applicable
- [ ] Docstrings updated for changed functions
- [ ] CHANGELOG.md entry added for user-facing changes

---

## 8. Pre-commit Configuration

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.6.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-json
      - id: detect-private-key          # Block accidental key commits
      - id: check-merge-conflict

  - repo: https://github.com/psf/black
    rev: 24.4.2
    hooks:
      - id: black
        args: [--line-length=100]

  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.4.9
    hooks:
      - id: ruff
        args: [--fix]

  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.10.0
    hooks:
      - id: mypy
        additional_dependencies: [types-all]
```

Install: `pre-commit install` (run once after cloning).

---

## 9. Environment Variables and Secrets

| Rule | Description |
|---|---|
| Never commit `.env` | Add `.env` to `.gitignore`; commit only `.env.example` |
| Secret rotation | JWT secret and DB passwords must be rotatable without code changes |
| No fallback defaults for secrets | `Settings.jwt_secret_key` must have no default — fail loudly if missing |
| Principle of least privilege | Each service account has only the permissions it needs |

```python
# ✅ Correct — fails at startup if secret missing
class Settings(BaseSettings):
    jwt_secret_key: SecretStr  # No default — required


# ❌ Wrong — insecure default
class Settings(BaseSettings):
    jwt_secret_key: str = "changeme"
```
