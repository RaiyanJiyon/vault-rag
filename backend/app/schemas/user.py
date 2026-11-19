import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleType = Literal["admin", "user", "hr_manager"]


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, description="Minimum 8 characters")
    role: RoleType = "user"


class UserUpdate(BaseModel):
    role: RoleType | None = None
    is_active: bool | None = None


class UserDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: str
    created_at: datetime
    is_active: bool
    last_login_at: datetime | None = None


class UserListResponse(BaseModel):
    total: int
    items: list[UserDetailResponse]
