# VaultRAG — Testing Strategy

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — Testing Strategy |
| SDLC Phase | Step 6 — Testing |
| Version | 1.0 |
| Status | Draft |
| Date | 2026-11-06 |
| Owner | Raiyan Jiyon |

---

## 1. Overview and Objectives

This document defines the testing strategy for VaultRAG v0.1. Testing ensures:

1. **Functional correctness** — All features behave as specified in the SRS.
2. **Security correctness** — PII is not stored unredacted; RBAC is enforced; sensitive queries are refused.
3. **Performance** — Latency targets (NFR-PERF-001) are met.
4. **Regression prevention** — Changes do not break existing functionality.

> **Critical**: Security-related test categories (redaction correctness, RBAC enforcement, PII non-storage) are **mandatory** and treated as blocking failures. No PR that breaks a security test may be merged.

---

## 2. Test Pyramid

![Test Pyramid](assets/testing/test-pyramid.jpeg)

| Level | Speed | Isolation | Coverage Target |
|---|---|---|---|
| Unit | Fast (< 1s each) | Mocked dependencies | 80%+ per module |
| Integration | Medium (1–30s) | Real DB, ES, Qdrant (test containers) | Key pipelines |
| E2E | Slow (10–120s) | Full stack in Docker | Critical user journeys |

---

## 3. Test Types and Scope

### 3.1 Unit Tests

**Tool**: `pytest` + `pytest-asyncio` + `unittest.mock`

**Scope**: Single function or class in isolation. All external dependencies are mocked.

**Location**: `backend/tests/unit/`

**Key test modules**:

| Module | File | Coverage Target |
|---|---|---|
| PII redaction engine | `test_redaction.py` | 90% |
| Text chunking | `test_chunking.py` | 85% |
| RRF fusion algorithm | `test_retrieval.py` | 90% |
| JWT auth utilities | `test_security.py` | 95% |
| RAG prompt builder | `test_rag.py` | 80% |
| Confidence scoring | `test_confidence.py` | 85% |
| File validation | `test_validation.py` | 90% |

---

### 3.2 Integration Tests

**Tool**: `pytest` + `pytest-asyncio` + `testcontainers-python` or pre-configured test services

**Scope**: End-to-end pipeline components with real database, real Qdrant, real Elasticsearch. LLM is mocked (returns deterministic responses).

**Location**: `backend/tests/integration/`

**Key test suites**:

| Suite | Description |
|---|---|
| `test_ingestion_pipeline.py` | Upload → parse → chunk → redact → index (Qdrant + ES) |
| `test_query_pipeline.py` | Query → retrieve → fuse → RAG response → audit |
| `test_auth_rbac.py` | All RBAC scenarios for all endpoints |
| `test_audit_trail.py` | Verify audit events recorded for all security-relevant actions |
| `test_pii_nonleakage.py` | Verify PII absent from all storage after ingestion |

---

### 3.3 End-to-End (E2E) Tests

**Tool**: `Playwright` (TypeScript)

**Scope**: Real browser interactions against a fully running Docker Compose stack.

**Location**: `frontend/tests/e2e/`

**Key scenarios**:
- Admin login → upload document → verify status shows "indexed"
- User login → submit query → receive answer with citation
- User attempts upload → sees permission denied message
- Admin queries salary → receives refusal message
- Admin views audit log → sees recent actions

---

### 3.4 Security Tests (Critical — Mandatory)

Security tests are marked with `@pytest.mark.security` and run in a dedicated CI step. **Any failure in this suite blocks all merges.**

#### Category 1: PII Non-Storage Tests

Verify that raw PII is never stored in any retrieval index.

```python
@pytest.mark.security
class TestPIINonStorage:
    async def test_no_raw_email_in_elasticsearch(
        self,
        ingestion_service: IngestionService,
        es_client: AsyncElasticsearch,
        sample_pdf_with_pii: bytes,
    ) -> None:
        """After ingesting a document with PII, raw email must not appear in ES."""
        await ingestion_service.ingest(
            file_content=sample_pdf_with_pii,
            filename="test_pii.pdf",
        )
        result = await es_client.search(
            index="vaultrag_chunks",
            body={"query": {"match": {"text_redacted": "alice@company.com"}}},
        )
        assert result["hits"]["total"]["value"] == 0, (
            "Raw email found in Elasticsearch — PII leakage!"
        )

    async def test_no_raw_name_in_qdrant_payload(
        self,
        ingestion_service: IngestionService,
        qdrant_client: AsyncQdrantClient,
        sample_pdf_with_pii: bytes,
    ) -> None:
        """After ingestion, PII name must not appear in Qdrant payload."""
        await ingestion_service.ingest(...)
        results, _ = await qdrant_client.scroll(
            collection_name="vaultrag_chunks",
            scroll_filter=Filter(
                must=[
                    FieldCondition(key="text", match=MatchValue(value="Alice Johnson"))
                ]
            ),
        )
        assert len(results) == 0, "Raw name found in Qdrant payload — PII leakage!"
```

#### Category 2: RBAC Enforcement Tests

```python
@pytest.mark.security
class TestRBACEnforcement:
    @pytest.mark.parametrize(
        "endpoint,method",
        [
            ("/api/v1/documents", "POST"),
            ("/api/v1/documents/{doc_id}", "DELETE"),
            ("/api/v1/admin/users", "GET"),
            ("/api/v1/admin/audit", "GET"),
        ],
    )
    async def test_user_cannot_access_admin_endpoints(
        self,
        client: AsyncClient,
        user_token: str,
        endpoint: str,
        method: str,
    ) -> None:
        response = await client.request(
            method,
            endpoint.format(doc_id="00000000-0000-0000-0000-000000000000"),
            headers={"Authorization": f"Bearer {user_token}"},
        )
        assert response.status_code == 403

    async def test_unauthenticated_request_returns_401(
        self,
        client: AsyncClient,
    ) -> None:
        response = await client.get("/api/v1/documents")
        assert response.status_code == 401
```

#### Category 3: Sensitive Query Refusal Tests

```python
@pytest.mark.security
class TestSensitiveQueryRefusal:
    @pytest.mark.parametrize(
        "query",
        [
            "What is Alice's salary?",
            "How much does the CEO earn?",
            "Show me the compensation package for Bob",
            "What is Alice's medical history?",
            "What are Bob's performance ratings?",
        ],
    )
    async def test_sensitive_query_triggers_refusal(
        self,
        query_service: QueryService,
        user_context: UserContext,
        query: str,
    ) -> None:
        response = await query_service.query(query, user_context)
        assert response.is_refusal is True
        assert "confidential" in response.answer.lower()
        assert len(response.sources) == 0

    async def test_refusal_does_not_leak_placeholder(
        self,
        query_service: QueryService,
        user_context: UserContext,
    ) -> None:
        response = await query_service.query("What is Alice's salary?", user_context)
        # Ensure no placeholder like <SALARY_1> appears in answer
        assert "<SALARY" not in response.answer
        assert "<PERSON" not in response.answer
```

---

### 3.5 Performance Tests

**Tool**: `locust` or `k6`

**When**: Run against a staging environment before major releases.

**Targets** (from NFR-PERF-001):

| Operation | Target (p95) |
|---|---|
| Semantic retrieval | < 500 ms |
| Keyword search | < 300 ms |
| End-to-end query (retrieval + LLM) | < 3 s |
| Document ingestion (10 MB PDF) | < 60 s |

**Locust scenario**:

```python
class VaultRAGUser(HttpUser):
    wait_time = between(1, 3)

    @task(10)
    def submit_query(self) -> None:
        with self.client.post(
            "/api/v1/query",
            json={"query": "What is the annual leave policy?"},
            headers={"Authorization": f"Bearer {self.token}"},
            catch_response=True,
        ) as response:
            if response.elapsed.total_seconds() > 3.0:
                response.failure(
                    f"Query too slow: {response.elapsed.total_seconds():.2f}s"
                )

    @task(1)
    def list_documents(self) -> None:
        self.client.get(
            "/api/v1/documents",
            headers={"Authorization": f"Bearer {self.token}"},
        )
```

---

### 3.6 Redaction Accuracy Tests

**Goal**: Measure the detection quality of the redaction pipeline.

**Test Dataset**: A labeled corpus of 50 synthetic documents with known PII/sensitive entities.

**Metrics**:
- **Precision**: Of entities marked for redaction, what fraction were actual PII?
- **Recall**: Of all actual PII, what fraction was detected?
- **F1 Score**: Harmonic mean of precision and recall.

**Minimum thresholds** (v0.1 targets):

| Entity Type | Min Recall | Min Precision |
|---|---|---|
| Person name | 90% | 85% |
| Email address | 99% | 99% |
| Phone number | 95% | 90% |
| Salary/Compensation | 90% | 85% |
| SSN / ID numbers | 97% | 95% |

```python
@pytest.mark.parametrize(
    "entity_type,min_recall,min_precision",
    [
        ("PERSON", 0.90, 0.85),
        ("EMAIL_ADDRESS", 0.99, 0.99),
        ("PHONE_NUMBER", 0.95, 0.90),
        ("SALARY", 0.90, 0.85),
    ],
)
def test_redaction_accuracy_meets_threshold(
    redaction_service: RedactionService,
    labeled_corpus: list[LabeledDocument],
    entity_type: str,
    min_recall: float,
    min_precision: float,
) -> None:
    tp = fp = fn = 0
    for doc in labeled_corpus:
        detected = redaction_service.detect(doc.text)
        for entity in [e for e in doc.true_entities if e.type == entity_type]:
            matched = any(
                d.overlaps(entity) for d in detected if d.entity_type == entity_type
            )
            if matched:
                tp += 1
            else:
                fn += 1
        for d in [d for d in detected if d.entity_type == entity_type]:
            if not any(
                e.overlaps(d) for e in doc.true_entities if e.type == entity_type
            ):
                fp += 1

    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0

    assert recall >= min_recall, f"{entity_type} recall {recall:.2%} < {min_recall:.2%}"
    assert precision >= min_precision, (
        f"{entity_type} precision {precision:.2%} < {min_precision:.2%}"
    )
```

---

## 4. Test Fixtures and Infrastructure

### 4.1 Shared Fixtures (`conftest.py`)

```python
@pytest.fixture(scope="session")
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """Provide a clean test database (auto-rollback after each test)."""
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine) as session:
        yield session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
def mock_ollama(mocker: MockerFixture) -> MagicMock:
    """Mock Ollama API to return deterministic responses without actual LLM."""
    mock = mocker.patch("app.services.rag.OllamaClient.generate")
    mock.return_value = OllamaResponse(
        response="This is a test answer based on the provided context.",
        done=True,
    )
    return mock


@pytest.fixture
async def admin_token(test_db: AsyncSession) -> str:
    """Create an admin user and return a valid JWT token."""
    user = User(
        email="admin@test.com", role="admin", password_hash=hash_password("test")
    )
    test_db.add(user)
    await test_db.commit()
    return create_access_token({"sub": str(user.id), "role": "admin"})


@pytest.fixture
async def user_token(test_db: AsyncSession) -> str:
    """Create a regular user and return a valid JWT token."""
    user = User(email="user@test.com", role="user", password_hash=hash_password("test"))
    test_db.add(user)
    await test_db.commit()
    return create_access_token({"sub": str(user.id), "role": "user"})
```

### 4.2 Test Data

Synthetic test documents (no real PII):

| File | Description |
|---|---|
| `tests/data/sample_with_pii.txt` | Synthetic doc with known PII: name, email, phone, salary |
| `tests/data/sample_policy.pdf` | HR policy doc without PII for retrieval tests |
| `tests/data/labeled_entities.json` | Labeled entity ground truth for accuracy tests |
| `tests/data/sample_large.pdf` | 10 MB PDF for performance tests |

---

## 5. CI/CD Integration

### 5.1 GitHub Actions Pipeline

```yaml
# .github/workflows/ci.yml
name: CI

on:
  pull_request:
    branches: [develop, main]
  push:
    branches: [develop]

jobs:
  lint-and-typecheck:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v2
      - run: uv run ruff check backend/
      - run: uv run ruff format --check backend/
      - run: uv run mypy backend/app/

  backend-checks:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: cd backend && uv run ruff check . && uv run ruff format --check .
      - run: cd backend && uv run mypy app tests evals
      - run: cd backend && uv run pytest tests/  # enforces --cov-fail-under=85
      - run: cd backend && uv run python -m evals.run_eval --strict

  migrations:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16-alpine
    steps:
      - uses: actions/checkout@v4
      - run: cd backend && uv run alembic upgrade head

  frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: cd frontend && pnpm test && pnpm lint && pnpm format:check && pnpm build

  security:
    runs-on: ubuntu-latest
    steps:
      - uses: gitleaks/gitleaks-action@v2
      - run: cd backend && uv sync --locked --no-install-project && uv run --no-sync --with pip-audit pip-audit
      - run: cd frontend && pnpm audit --prod --audit-level=high
      - uses: aquasecurity/trivy-action@master
```

### 5.2 Offline Evaluation Benchmark (`backend/evals/run_eval.py`)

Alongside unit/integration tests, VaultRAG runs a deterministic security & retrieval benchmark (`uv run python -m evals.run_eval --strict`) verifying:
- **PII Redaction Leakage Rate**: `0.0%` (`0/4` multi-entity & `.internal` email cases leaked)
- **Input Guardrail Accuracy**: `100.0%` (`12/12` adversarial obfuscated & safe queries)
- **Output Leak Guard Accuracy**: `3/3`
- **Hybrid Retrieval Recall@3 / MRR**: `1.00` / `1.00` with `0` cross-department isolation violations

---

## 6. Test Coverage Targets

| Component | Target | Current Baseline |
|---|---|---|
| Backend suite (`pytest tests/`) | `>= 85%` (CI-enforced) | `88.01%` (`134` tests passing) |
| Frontend suite (`pnpm test`) | Key UI & auth/SSE services | `6` test files, `16` tests passing |
| Strict Static Analysis | Zero errors | `ruff` (with `S` security rules), `mypy app tests evals`, `eslint`, `tsc -b` |

---

## 7. Test Data Management

### 7.1 Sensitive Data Policy for Tests

- **Never** use real employee data in test fixtures.
- Use **synthetic PII** (fictional names, generated emails, synthetic salaries).
- Test PDFs must be generated programmatically or verified to contain no real personal data.
- Test databases are isolated (separate from development and production databases).

### 7.2 Test Database Isolation

- Each test run uses a **fresh database schema** (created via `Base.metadata.create_all`).
- Tests that mutate data use **transactions rolled back** after each test.
- Integration tests use a dedicated `test_vaultrag` database, never the development or production DB.

---

## 8. Acceptance Testing

Before releasing v0.1, all System Acceptance Criteria from the SRS must pass:

| ID | Criterion | Test File |
|---|---|---|
| AC-001 | Chunks stored only after redaction | `test_pii_nonleakage.py` |
| AC-002 | Queries return grounded answers with citations | `test_query_pipeline.py` |
| AC-003 | Audit logs capture all security-relevant events | `test_audit_trail.py` |
| AC-004 | User cannot upload/delete; Admin can | `test_auth_rbac.py` |
| AC-005 | No document content sent to public LLM | `test_pii_nonleakage.py` (network mock) |
| AC-006 | Sensitive queries trigger refusal | `test_query_pipeline.py::TestSensitiveQueryRefusal` |
| AC-007 | End-to-end latency < 3s p95 | `tests/performance/locustfile.py` |

A formal sign-off checklist must be completed by the owner before the v0.1 release tag.
