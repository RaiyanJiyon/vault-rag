import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

RoleType = Literal["admin", "user", "hr_manager"]


class UserCreate(BaseModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=1024, description="Minimum 8 characters")
    role: RoleType = "user"

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, v: object) -> object:
        if isinstance(v, str):
            return v.strip().lower()
        return v

    @field_validator("password")
    @classmethod
    def validate_password_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Password cannot be whitespace only")
        return v


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: RoleType | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "UserUpdate":
        if self.role is None and self.is_active is None:
            raise ValueError("At least one field ('role' or 'is_active') must be provided")
        return self


class UserDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: str
    created_at: datetime
    is_active: bool
    last_login_at: datetime | None = None


class UserListResponse(BaseModel):
    total: int = Field(ge=0)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1)
    items: list[UserDetailResponse]
