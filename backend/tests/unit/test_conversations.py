import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.conversation import Conversation, ConversationMessage
from app.models.user import User


def _make_user(role: str = "user") -> User:
    return User(
        id=uuid.uuid4(),
        email=f"{role}@vaultrag.io",
        password_hash="mock_hash",
        role=role,
        is_active=True,
        created_at=datetime.now(UTC),
    )


def _mock_scalar_result(value: object) -> MagicMock:
    res = MagicMock()
    res.scalar_one.return_value = value
    res.scalar_one_or_none.return_value = value
    return res


def _mock_scalars_result(items: list[object]) -> MagicMock:
    res = MagicMock()
    res.scalars.return_value.all.return_value = items
    return res


@pytest.mark.asyncio
async def test_create_conversation_for_user_and_forbidden_for_admin() -> None:
    user = _make_user("user")
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.refresh.side_effect = lambda obj: setattr(obj, "id", obj.id or uuid.uuid4())

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/api/v1/conversations")
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "New chat"
        assert uuid.UUID(data["id"])
        mock_db.commit.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()

    admin = _make_user("admin")
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/api/v1/conversations")
        assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_conversations_returns_paginated_summaries() -> None:
    user = _make_user("user")
    now = datetime.now(UTC)
    conv = Conversation(
        id=uuid.uuid4(),
        owner_id=user.id,
        title="Leave policy",
        is_pinned=True,
        allowed_departments=["General", "Engineering", "Operations"],
        created_at=now,
        updated_at=now,
    )

    mock_db = AsyncMock()
    mock_db.scalar.return_value = 1
    mock_db.execute.return_value = _mock_scalars_result([conv])

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/conversations?page=1&page_size=20")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["title"] == "Leave policy"
        assert data["items"][0]["is_pinned"] is True
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_conversation_detail_and_scope_isolation() -> None:
    user = _make_user("user")
    now = datetime.now(UTC)
    conv = Conversation(
        id=uuid.uuid4(),
        owner_id=user.id,
        title="Engineering chat",
        is_pinned=False,
        allowed_departments=["General", "Engineering"],
        created_at=now,
        updated_at=now,
    )
    msg = ConversationMessage(
        id=uuid.uuid4(),
        conversation_id=conv.id,
        role="user",
        content="What is the onboarding guide?",
        sources=[],
        is_refusal=False,
        created_at=now,
    )

    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _mock_scalar_result(conv),
        _mock_scalars_result([msg]),
    ]

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(f"/api/v1/conversations/{conv.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["title"] == "Engineering chat"
        assert len(data["messages"]) == 1
    finally:
        app.dependency_overrides.clear()

    # Conversation created under HR scope must return 404 for standard user
    hr_conv = Conversation(
        id=uuid.uuid4(),
        owner_id=user.id,
        title="HR chat",
        is_pinned=False,
        allowed_departments=["HR", "General"],
        created_at=now,
        updated_at=now,
    )
    mock_db2 = AsyncMock()
    mock_db2.execute.return_value = _mock_scalar_result(hr_conv)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: mock_db2
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(f"/api/v1/conversations/{hr_conv.id}")
        assert resp.status_code == 404
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_update_conversation_rename_pin_and_validation() -> None:
    user = _make_user("hr_manager")
    now = datetime.now(UTC)
    conv = Conversation(
        id=uuid.uuid4(),
        owner_id=user.id,
        title="Initial",
        is_pinned=False,
        allowed_departments=["HR", "General"],
        created_at=now,
        updated_at=now,
    )

    mock_db = AsyncMock()
    mock_db.execute.return_value = _mock_scalar_result(conv)

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ok_resp = await client.patch(
                f"/api/v1/conversations/{conv.id}",
                json={"title": "  Renamed Chat  ", "is_pinned": True},
            )
            blank_resp = await client.patch(
                f"/api/v1/conversations/{conv.id}",
                json={"title": "   "},
            )
            empty_resp = await client.patch(
                f"/api/v1/conversations/{conv.id}",
                json={},
            )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["title"] == "Renamed Chat"
        assert ok_resp.json()["is_pinned"] is True
        assert blank_resp.status_code == 422
        assert empty_resp.status_code == 422
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_delete_conversation_success_and_not_found() -> None:
    user = _make_user("user")
    now = datetime.now(UTC)
    conv = Conversation(
        id=uuid.uuid4(),
        owner_id=user.id,
        title="Delete me",
        is_pinned=False,
        allowed_departments=["General"],
        created_at=now,
        updated_at=now,
    )

    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _mock_scalar_result(conv),
        _mock_scalar_result(None),
    ]

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            del_ok = await client.delete(f"/api/v1/conversations/{conv.id}")
            del_missing = await client.delete(f"/api/v1/conversations/{uuid.uuid4()}")
        assert del_ok.status_code == 204
        assert del_missing.status_code == 404
        mock_db.delete.assert_awaited_once_with(conv)
    finally:
        app.dependency_overrides.clear()
