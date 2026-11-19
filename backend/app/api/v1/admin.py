import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import AdminUser
from app.core.security import hash_password
from app.models.user import User
from app.schemas.user import (
    UserCreate,
    UserDetailResponse,
    UserListResponse,
    UserUpdate,
)

router = APIRouter()


@router.get(
    "/users",
    response_model=UserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all users (Admin only)",
)
async def list_users(
    _: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserListResponse:
    """Retrieve a list of all users."""
    count_stmt = select(func.count()).select_from(User)
    total_result = await db.execute(count_stmt)
    total = total_result.scalar_one()

    query = select(User).order_by(User.created_at.desc())
    result = await db.execute(query)
    users = result.scalars().all()

    items = [UserDetailResponse.model_validate(u) for u in users]
    return UserListResponse(total=total, items=items)


@router.post(
    "/users",
    response_model=UserDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user (Admin only)",
)
async def create_user(
    user_in: UserCreate,
    _: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserDetailResponse:
    """Create a new user account with a hashed password."""
    # Check if email is already registered
    existing_stmt = select(User).where(User.email == str(user_in.email))
    existing = await db.execute(existing_stmt)
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User with email '{user_in.email}' already exists",
        )

    user = User(
        email=str(user_in.email),
        password_hash=hash_password(user_in.password),
        role=user_in.role,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return UserDetailResponse.model_validate(user)


@router.patch(
    "/users/{user_id}",
    response_model=UserDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Update user role or active status (Admin only)",
)
async def update_user(
    user_id: uuid.UUID,
    user_update: UserUpdate,
    _: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserDetailResponse:
    """Update a user's role or active status."""
    stmt = select(User).where(User.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found",
        )

    if user_update.role is not None:
        user.role = user_update.role
    if user_update.is_active is not None:
        user.is_active = user_update.is_active

    await db.commit()
    await db.refresh(user)

    return UserDetailResponse.model_validate(user)


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate a user (Admin only)",
)
async def deactivate_user(
    user_id: uuid.UUID,
    current_user: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """Deactivate (soft-delete) a user account."""
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own admin account",
        )

    stmt = select(User).where(User.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found",
        )

    user.is_active = False
    await db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
