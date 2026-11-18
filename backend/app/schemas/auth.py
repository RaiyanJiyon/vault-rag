from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Request body for user login."""

    email: EmailStr
    password: str = Field(min_length=1)


class UserResponse(BaseModel):
    """Public user information returned by authentication endpoints."""

    id: str
    email: EmailStr
    role: str


class LoginResponse(BaseModel):
    """Response returned after successful login."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = 86400
    user: UserResponse
