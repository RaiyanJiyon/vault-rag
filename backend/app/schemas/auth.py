import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class LoginRequest(BaseModel):
    """Request body for user login."""

    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, v: object) -> object:
        if isinstance(v, str):
            return v.strip().lower()
        return v


class UserResponse(BaseModel):
    """Public user information returned by authentication endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: str


class LoginResponse(BaseModel):
    """Response returned after successful login or token refresh (tokens stored in HttpOnly cookies)."""

    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int = Field(gt=0)
    user: UserResponse
