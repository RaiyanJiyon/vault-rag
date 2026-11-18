from datetime import UTC, datetime, timedelta
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# Password hashing configuration.
pwd_context = CryptContext(
    schemas=["bcrypt"],  # Use bcrypt for hashing passwords
    deprecated="auto",  # Automatically handle deprecated hashing algorithms
)


def hash_password(password: str) -> str:
    """
    Hash a plaintext password using bcrypt.

    Args:
        password (str): The plaintext password to hash.

    Returns:
        str: The hashed password.
    """
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plaintext password against a hashed password.

    Args:
        plain_password (str): The plaintext password to verify.
        hashed_password (str): The hashed password to compare against.

    Returns:
        bool: True if the passwords match, False otherwise.
    """
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    """
    Create a JWT access token.

    Args:
        data (dict[str, Any]): The data to encode in the token.
        expires_delta (timedelta | None): Optional expiration time for the token.

    Returns:
        str: The encoded JWT access token.
    """
    to_encode = data.copy()

    expire = datetime.now(UTC) + (expires_delta or timedelta(minutes=1440))

    to_encode.update(
        {
            "iat": datetime.now(UTC),
            "exp": expire,
            "type": "access",
        }
    )

    secret_key = settings.jwt_secret_key.get_secret_value()

    return jwt.encode(
        to_encode,
        secret_key,
        algorithm=settings.jwt_algorithm,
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
