from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings


def hash_password(password: str) -> str:
    """
    Hash a plaintext password using bcrypt.

    Args:
        password (str): The plaintext password to hash.

    Returns:
        str: The hashed password.
    """
    pwd_bytes = password.encode("utf-8")  # Convert the password to bytes
    salt = bcrypt.gensalt()  # Generate a random salt
    return bcrypt.hashpw(pwd_bytes, salt).decode("utf-8")  # Hash the password and return as string


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plaintext password against a hashed password.

    Args:
        plain_password (str): The plaintext password to verify.
        hashed_password (str): The hashed password to compare against.

    Returns:
        bool: True if the passwords match, False otherwise.
    """
    pwd_bytes = plain_password.encode("utf-8")
    hash_bytes = hashed_password.encode("utf-8")
    return bcrypt.checkpw(pwd_bytes, hash_bytes)


def _create_token(
    data: dict[str, Any],
    token_type: str,
    expires_delta: timedelta,
) -> str:
    """
    Create a JWT token (access or refresh).

    Args:
        data (dict[str, Any]): The data to encode in the token.
        token_type (str): The type of token ("access" or "refresh").
        expires_delta (timedelta): The expiration time for the token.
    """
    now = datetime.now(UTC)
    payload = data.copy()

    payload.update(
        {
            "iat": now,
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
    """
    Create a JWT access token.

    Args:
        data (dict[str, Any]): The data to encode in the token.
        expires_delta (timedelta | None): Optional expiration time for the token.

    Returns:
        str: The encoded JWT access token.
    """
    return _create_token(
        data=data,
        token_type="access",
        expires_delta=expires_delta or timedelta(minutes=1440),
    )


def create_refresh_token(
    data: dict[str, Any],
    expires_delta: timedelta | None = None,
) -> str:
    """
    Create a JWT refresh token.

    Args:
        data (dict[str, Any]): The data to encode in the token.
        expires_delta (timedelta | None): Optional expiration time for the token.

    Returns:
        str: The encoded JWT refresh token.
    """
    return _create_token(
        data=data,
        token_type="refresh",
        expires_delta=expires_delta or timedelta(days=7),
    )


def decode_access_token(token: str) -> dict[str, Any] | None:
    """
    Decode a JWT access token.

    Args:
        token (str): The JWT access token to decode.

    Returns:
        dict[str, Any]: The decoded data from the token.

    Raises:
        HTTPException: If the token is invalid or expired.
    """
    try:
        secret_key = settings.jwt_secret_key.get_secret_value()

        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[settings.jwt_algorithm],
        )

        if payload.get("type") != "access":
            return None

        if not payload.get("sub"):
            return None

        return payload

    except JWTError:
        return None
