import ipaddress
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Request

from app.core.config import settings

# OWASP-aligned Argon2id password hasher (no 72-byte truncation limit)
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

# Pre-computed dummy Argon2id hash used for constant-time missing-user login checks
DUMMY_PASSWORD_HASH: str = _password_hasher.hash("vaultrag-timing-constant-dummy-password")

# Single-process in-memory revocation registry mapping jti -> expiration unix timestamp
_revoked_jtis: dict[str, float] = {}
_revocation_lock = threading.Lock()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash in constant time."""
    if not plain_password or not hashed_password:
        return False
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def needs_rehash(hashed_password: str) -> bool:
    """Return True if an Argon2id hash should be upgraded to current parameters."""
    try:
        return _password_hasher.check_needs_rehash(hashed_password)
    except Exception:
        return False


def revoke_token_jti(jti: str | None, exp_timestamp: float | int | None = None) -> None:
    """Record a JWT ID (`jti`) as revoked until its expiration timestamp."""
    if not jti:
        return
    now = time.time()
    expiry = float(exp_timestamp) if exp_timestamp is not None else now + (settings.refresh_token_expire_days * 86400)
    with _revocation_lock:
        expired = [k for k, v in _revoked_jtis.items() if v <= now]
        for k in expired:
            del _revoked_jtis[k]
        _revoked_jtis[jti] = expiry


def is_token_revoked(jti: str | None) -> bool:
    """Check whether a JWT ID (`jti`) has been revoked."""
    if not jti:
        return False
    now = time.time()
    with _revocation_lock:
        exp = _revoked_jtis.get(jti)
        if exp is None:
            return False
        if exp <= now:
            del _revoked_jtis[jti]
            return False
        return True


def _create_token(
    data: dict[str, Any],
    token_type: str,
    expires_delta: timedelta,
) -> str:
    """Create a signed JWT token (access or refresh) with standard registered claims."""
    now = datetime.now(UTC)
    payload = data.copy()

    payload.update(
        {
            "jti": str(uuid.uuid4()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "iat": now,
            "nbf": now,
            "exp": now + expires_delta,
            "type": token_type,
        }
    )

    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    """Create a short-lived JWT access token."""
    ttl = expires_delta if expires_delta is not None else timedelta(minutes=settings.access_token_expire_minutes)
    return _create_token(
        data=data,
        token_type="access",  # noqa: S106
        expires_delta=ttl,
    )


def create_refresh_token(
    data: dict[str, Any],
    expires_delta: timedelta | None = None,
) -> str:
    """Create a JWT refresh token."""
    ttl = expires_delta if expires_delta is not None else timedelta(days=settings.refresh_token_expire_days)
    return _create_token(
        data=data,
        token_type="refresh",  # noqa: S106
        expires_delta=ttl,
    )


def _decode_token(token: str, expected_type: str) -> dict[str, Any] | None:
    """Decode and strictly validate a JWT token of the expected type."""
    try:
        secret_key = settings.jwt_secret_key.get_secret_value()
        payload: dict[str, Any] = jwt.decode(
            token,
            secret_key,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={
                "require": ["exp", "iat", "sub", "type"],
            },
        )

        if payload.get("type") != expected_type:
            return None

        sub = payload.get("sub")
        if not isinstance(sub, str) or not sub:
            return None

        jti = payload.get("jti")
        if isinstance(jti, str) and is_token_revoked(jti):
            return None

        return payload

    except jwt.InvalidTokenError:
        return None


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Decode and validate a JWT access token. Returns payload dict or None if invalid/expired."""
    return _decode_token(token, expected_type="access")


def decode_refresh_token(token: str) -> dict[str, Any] | None:
    """Decode and validate a JWT refresh token. Returns payload dict or None if invalid/expired."""
    return _decode_token(token, expected_type="refresh")


_TRUSTED_PROXY_NETWORKS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
)


def _is_trusted_proxy_host(host: str) -> bool:
    if host == "testclient":
        return True
    try:
        ip = ipaddress.ip_address(host)
        return any(ip in net for net in _TRUSTED_PROXY_NETWORKS)
    except ValueError:
        return False


def normalize_ip(raw_ip: str | None) -> str | None:
    """Normalize an IP string and reject invalid addresses."""
    if not raw_ip:
        return None
    candidate = raw_ip.split(",")[0].strip()
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def resolve_client_ip(request: Request) -> str | None:
    """
    Resolve the client IP address, trusting X-Forwarded-For only when the immediate
    socket peer is a local/private reverse proxy.
    """
    peer_host = request.client.host if request.client and request.client.host else None
    if peer_host and _is_trusted_proxy_host(peer_host):
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return normalize_ip(forwarded)
    return normalize_ip(peer_host)
