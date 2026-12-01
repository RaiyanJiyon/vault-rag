import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.main import app
from app.models.user import User


def _mock_scalar_result(value: object) -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


@pytest.mark.security
def test_argon2id_long_passphrase_no_72_byte_limit() -> None:
    long_password = "correct-horse-battery-staple-" * 4  # > 110 bytes
    hashed = hash_password(long_password)
    assert hashed.startswith("$argon2id$")
    assert verify_password(long_password, hashed) is True
    assert verify_password(long_password[:-1] + "x", hashed) is False
    assert verify_password(long_password, "not-a-valid-hash") is False


@pytest.mark.security
def test_jwt_missing_exp_claim_is_rejected() -> None:
    token_without_exp = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "iat": datetime.now(UTC),
            "type": "access",
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    assert decode_access_token(token_without_exp) is None


@pytest.mark.security
@pytest.mark.asyncio
async def test_login_sets_httponly_and_csrf_cookies_and_me_authenticates() -> None:
    user = User(
        id=uuid.uuid4(),
        email="alice@vaultrag.io",
        password_hash=hash_password("StrongPassphrase!123"),
        role="hr_manager",
        is_active=True,
    )
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.execute.return_value = _mock_scalar_result(user)

    app.dependency_overrides[get_db] = lambda: mock_db

    with patch("app.api.v1.endpoints.auth.record_audit_event", new_callable=AsyncMock):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            login_resp = await client.post(
                "/api/v1/auth/login",
                json={"email": "Alice@vaultrag.io", "password": "StrongPassphrase!123"},
            )
            assert login_resp.status_code == 200
            body = login_resp.json()
            assert "access_token" not in body
            assert "refresh_token" not in body
            assert body["user"]["email"] == "alice@vaultrag.io"
            assert body["user"]["role"] == "hr_manager"

            assert settings.access_cookie_name in login_resp.cookies
            assert settings.refresh_cookie_name in login_resp.cookies
            assert settings.csrf_cookie_name in login_resp.cookies

            set_cookie_headers = login_resp.headers.get_list("set-cookie")
            access_header = next(h for h in set_cookie_headers if h.startswith(f"{settings.access_cookie_name}="))
            refresh_header = next(h for h in set_cookie_headers if h.startswith(f"{settings.refresh_cookie_name}="))
            assert "httponly" in access_header.lower()
            assert "httponly" in refresh_header.lower()

            me_resp = await client.get("/api/v1/auth/me")
            assert me_resp.status_code == 200
            assert me_resp.json()["email"] == "alice@vaultrag.io"


@pytest.mark.security
@pytest.mark.asyncio
async def test_csrf_protection_enforced_for_cookie_authenticated_mutations() -> None:
    user = User(
        id=uuid.uuid4(),
        email="admin@vaultrag.io",
        password_hash=hash_password("AdminPass!123"),
        role="admin",
        is_active=True,
    )
    access_token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role}, expires_delta=timedelta(minutes=15))
    refresh_token = create_refresh_token({"sub": str(user.id)})

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.execute.return_value = _mock_scalar_result(user)
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch("app.api.v1.endpoints.auth.record_audit_event", new_callable=AsyncMock):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies={
                settings.access_cookie_name: access_token,
                settings.refresh_cookie_name: refresh_token,
                settings.csrf_cookie_name: "expected-csrf-token",
            },
        ) as client:
            # Missing CSRF header -> 403
            missing_csrf = await client.post("/api/v1/auth/refresh")
            assert missing_csrf.status_code == 403

            # Wrong CSRF header -> 403
            bad_csrf = await client.post(
                "/api/v1/auth/refresh",
                headers={settings.csrf_header_name: "wrong-token"},
            )
            assert bad_csrf.status_code == 403

            # Matching CSRF header -> 200 and rotates tokens
            ok_refresh = await client.post(
                "/api/v1/auth/refresh",
                headers={settings.csrf_header_name: "expected-csrf-token"},
            )
            assert ok_refresh.status_code == 200

            # Replaying rotated old refresh token fails with 401
            new_csrf = ok_refresh.cookies[settings.csrf_cookie_name]
            client.cookies.set(settings.refresh_cookie_name, refresh_token)
            replay_resp = await client.post(
                "/api/v1/auth/refresh",
                headers={settings.csrf_header_name: new_csrf},
            )
            assert replay_resp.status_code == 401

            # Logout revokes current access token and clears cookies
            logout_resp = await client.post(
                "/api/v1/auth/logout",
                headers={settings.csrf_header_name: new_csrf},
            )
            assert logout_resp.status_code == 204
            me_after_logout = await client.get(
                "/api/v1/auth/me",
                cookies={settings.access_cookie_name: access_token},
            )
            assert me_after_logout.status_code == 401
