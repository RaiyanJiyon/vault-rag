from datetime import timedelta

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hashing() -> None:
    raw_password = "SuperSecretPassword123!"
    hashed = hash_password(raw_password)

    assert hashed != raw_password
    assert verify_password(raw_password, hashed) is True
    assert verify_password("IncorrectPassword", hashed) is False


def test_access_token_creation_and_decoding() -> None:
    payload = {"sub": "550e8400-e29b-41d4-a716-446655440000", "email": "test@company.com", "role": "admin"}
    token = create_access_token(payload)

    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded["sub"] == payload["sub"]
    assert decoded["email"] == payload["email"]
    assert decoded["role"] == payload["role"]
    assert decoded["type"] == "access"


def test_decode_invalid_token() -> None:
    assert decode_access_token("invalid.token.signature") is None


def test_refresh_token_rejected_as_access_token() -> None:
    payload = {"sub": "550e8400-e29b-41d4-a716-446655440000"}
    refresh_token = create_refresh_token(payload)

    # decode_access_token strictly expects type == "access"
    assert decode_access_token(refresh_token) is None


def test_expired_token_returns_none() -> None:
    payload = {"sub": "550e8400-e29b-41d4-a716-446655440000"}
    token = create_access_token(payload, expires_delta=timedelta(seconds=-10))

    assert decode_access_token(token) is None
