import uuid

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.dependencies import get_current_user
from app.core.permissions import require_admin, require_role
from app.main import app
from app.models.user import User

client = TestClient(app)


@pytest.fixture
def admin_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="admin@test.com",
        password_hash="mock_hash",
        role="admin",
        is_active=True,
    )


@pytest.fixture
def regular_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="user@test.com",
        password_hash="mock_hash",
        role="user",
        is_active=True,
    )


@pytest.fixture
def hr_manager_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="hr@test.com",
        password_hash="mock_hash",
        role="hr_manager",
        is_active=True,
    )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/documents"),
        ("POST", "/api/v1/query"),
        ("GET", "/api/v1/admin/users"),
        ("POST", "/api/v1/admin/users"),
        ("GET", "/api/v1/admin/audit"),
        ("GET", "/api/v1/admin/compliance"),
        ("GET", "/api/v1/admin/analytics"),
    ],
)
def test_unauthenticated_requests_return_401(method: str, path: str) -> None:
    app.dependency_overrides.clear()
    response = client.request(method, path)
    assert response.status_code == 401


def test_user_gets_403_on_upload(regular_user: User) -> None:
    """DoD verification: User gets 403 on upload."""
    app.dependency_overrides[get_current_user] = lambda: regular_user
    try:
        response = client.post(
            "/api/v1/documents",
            files={"file": ("test.txt", b"plain content", "text/plain")},
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_user_gets_403_on_delete_document(regular_user: User) -> None:
    app.dependency_overrides[get_current_user] = lambda: regular_user
    try:
        response = client.delete(f"/api/v1/documents/{uuid.uuid4()}")
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/admin/users"),
        ("POST", "/api/v1/admin/users"),
        ("PATCH", f"/api/v1/admin/users/{uuid.uuid4()}"),
        ("DELETE", f"/api/v1/admin/users/{uuid.uuid4()}"),
        ("GET", "/api/v1/admin/audit"),
        ("GET", "/api/v1/admin/compliance"),
        ("GET", "/api/v1/admin/analytics"),
    ],
)
@pytest.mark.parametrize("role_fixture", ["regular_user", "hr_manager_user"])
def test_non_admin_gets_403_on_all_admin_routes(
    method: str,
    path: str,
    role_fixture: str,
    request: pytest.FixtureRequest,
) -> None:
    user: User = request.getfixturevalue(role_fixture)
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        response = client.request(method, path)
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_require_role_direct(admin_user: User, regular_user: User) -> None:
    admin_checker = require_role("admin")
    assert await admin_checker(admin_user) == admin_user

    with pytest.raises(HTTPException) as exc_info:
        await admin_checker(regular_user)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_require_admin_direct(admin_user: User, regular_user: User) -> None:
    assert await require_admin(admin_user) == admin_user

    with pytest.raises(HTTPException) as exc_info:
        await require_admin(regular_user)
    assert exc_info.value.status_code == 403
