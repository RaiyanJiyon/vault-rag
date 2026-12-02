import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.audit_event import AuditEvent
from app.models.user import User


@pytest.fixture
def admin_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="admin@vaultrag.io",
        password_hash="mock_hash",
        role="admin",
        is_active=True,
        created_at=datetime.now(UTC),
    )


def _mock_scalar_result(value: object) -> MagicMock:
    result = MagicMock()
    result.scalar_one.return_value = value
    result.scalar_one_or_none.return_value = value
    return result


def _mock_scalars_result(items: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = items
    return result


@pytest.mark.asyncio
async def test_admin_list_users(admin_user: User) -> None:
    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _mock_scalar_result(1),
        _mock_scalars_result([admin_user]),
    ]

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/admin/users")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["email"] == "admin@vaultrag.io"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_cannot_deactivate_self(admin_user: User) -> None:
    mock_db = AsyncMock()
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.delete(f"/api/v1/admin/users/{admin_user.id}")
        assert response.status_code == 400
        assert "own admin account" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_create_user_duplicate_email_returns_409(admin_user: User) -> None:
    mock_db = AsyncMock()
    mock_db.execute.return_value = _mock_scalar_result(admin_user)

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/admin/users",
                json={"email": "admin@vaultrag.io", "password": "Password123!", "role": "user"},
            )
        assert response.status_code == 409
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_list_audit_events(admin_user: User) -> None:
    event = AuditEvent(
        id=uuid.uuid4(),
        actor_id=admin_user.id,
        actor_email=admin_user.email,
        action_type="QUERY_SUBMITTED",
        timestamp=datetime.now(UTC),
        ip_address="127.0.0.1",
        user_agent="pytest",
        request_metadata={"query": "leave policy"},
        response_metadata={},
        source_refs=[],
        success=True,
        error_detail=None,
    )

    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _mock_scalar_result(1),
        _mock_scalars_result([event]),
    ]

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/admin/audit?action_type=QUERY_SUBMITTED")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["action_type"] == "QUERY_SUBMITTED"
        assert data["items"][0]["ip_address"] == "127.0.0.1"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_compliance_summary(admin_user: User) -> None:
    event = AuditEvent(
        id=uuid.uuid4(),
        actor_id=admin_user.id,
        actor_email=admin_user.email,
        action_type="DOCUMENT_UPLOAD",
        timestamp=datetime.now(UTC),
        success=True,
    )

    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _mock_scalar_result(3),  # total_docs
        _mock_scalar_result(2),  # indexed_docs
        _mock_scalar_result(1),  # failed_docs
        _mock_scalar_result(45),  # total_chunks
        _mock_scalar_result(12),  # total_pii (RedactionLog count)
        _mock_scalars_result([event]),  # recent events
    ]

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/admin/compliance")
        assert response.status_code == 200
        data = response.json()
        assert data["total_documents"] == 3
        assert data["documents_fully_indexed"] == 2
        assert data["documents_failed"] == 1
        assert data["total_chunks"] == 45
        assert data["total_pii_redacted"] == 12
        assert len(data["recent_audit_events"]) == 1
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_analytics_summary(admin_user: User) -> None:
    doc_id = uuid.uuid4()

    redaction_res = MagicMock()
    redaction_res.all.return_value = [("PERSON", 2), ("EMAIL", 1)]

    refs_res = MagicMock()
    refs_res.all.return_value = [
        ([{"document_id": str(doc_id), "chunk_index": 0}, {"document_id": str(doc_id), "chunk_index": 1}],),
        ([{"document_id": str(doc_id), "chunk_index": 2}],),
    ]

    top_docs_res = MagicMock()
    top_docs_res.all.return_value = [(doc_id, "hr_policy_2026.docx")]

    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _mock_scalar_result(12),  # total_queries
        redaction_res,  # grouped RedactionLog counts
        refs_res,  # RESPONSE_GENERATED source_refs
        top_docs_res,  # active Document lookup
    ]

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/admin/analytics?period=week")
        assert response.status_code == 200
        data = response.json()
        assert data["period"] == "week"
        assert data["query_volume"]["total"] == 12
        assert data["redaction_stats"]["total_entities_redacted"] == 3
        assert data["redaction_stats"]["by_type"] == {"PERSON": 2, "EMAIL": 1}
        assert data["top_documents"] == [{"document_id": str(doc_id), "filename": "hr_policy_2026.docx", "query_hits": 2}]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_create_user_and_audit_log(admin_user: User) -> None:
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.execute.side_effect = [_mock_scalar_result(None)]
    mock_db.refresh.side_effect = lambda obj: setattr(obj, "created_at", datetime.now(UTC))

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/admin/users",
                json={"email": "NewUser@VaultRAG.io", "password": "StrongPassword123!", "role": "hr_manager"},
            )
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@vaultrag.io"
        assert data["role"] == "hr_manager"
        assert data["is_active"] is True
        assert mock_db.add.call_count == 2  # User + USER_CREATED AuditEvent
        mock_db.commit.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_update_user_and_self_demotion_blocked(admin_user: User) -> None:
    target_user = User(
        id=uuid.uuid4(),
        email="employee@vaultrag.io",
        password_hash="mock_hash",
        role="user",
        is_active=True,
        created_at=datetime.now(UTC),
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.execute.side_effect = [_mock_scalar_result(target_user)]

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            self_resp = await client.patch(
                f"/api/v1/admin/users/{admin_user.id}",
                json={"role": "user"},
            )
            assert self_resp.status_code == 400

            ok_resp = await client.patch(
                f"/api/v1/admin/users/{target_user.id}",
                json={"role": "hr_manager", "is_active": False},
            )
        assert ok_resp.status_code == 200
        body = ok_resp.json()
        assert body["role"] == "hr_manager"
        assert body["is_active"] is False
        mock_db.commit.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_deactivate_user_and_not_found(admin_user: User) -> None:
    target_user = User(
        id=uuid.uuid4(),
        email="target@vaultrag.io",
        password_hash="mock_hash",
        role="user",
        is_active=True,
        created_at=datetime.now(UTC),
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.execute.side_effect = [
        _mock_scalar_result(target_user),
        _mock_scalar_result(None),
    ]

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ok_resp = await client.delete(f"/api/v1/admin/users/{target_user.id}")
            missing_resp = await client.delete(f"/api/v1/admin/users/{uuid.uuid4()}")
        assert ok_resp.status_code == 204
        assert target_user.is_active is False
        assert missing_resp.status_code == 404
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_audit_rejects_inverted_date_range(admin_user: User) -> None:
    mock_db = AsyncMock()
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/admin/audit?from_ts=2026-05-10T00:00:00Z&to_ts=2026-05-01T00:00:00Z")
        assert response.status_code == 400
    finally:
        app.dependency_overrides.clear()
