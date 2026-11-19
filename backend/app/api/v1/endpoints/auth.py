from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    UserResponse,
)
from app.services.audit import AuditAction, AuditEventData, record_audit_event

router = APIRouter()


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
)
async def login(
    login_data: LoginRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LoginResponse:
    """
    Authenticate a user and return access and refresh tokens.

    Args:
        login_data (LoginRequest): The login request data containing email and password.
        request (Request): The incoming HTTP request.
        db (AsyncSession): The database session dependency.

    Returns:
        LoginResponse: The response containing access and refresh tokens.
    """

    # Find the user by email
    result = await db.execute(select(User).where(User.email == str(login_data.email)))
    user = result.scalar_one_or_none()

    # Reject invalid credentials
    if user is None or not verify_password(
        login_data.password,
        user.password_hash,
    ):
        await record_audit_event(
            db=db,
            event_data=AuditEventData(
                action_type=AuditAction.USER_LOGIN,
                actor_email=str(login_data.email),
                success=False,
                error_detail="Invalid credentials",
            ),
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Reject inactive accounts
    if not user.is_active:
        await record_audit_event(
            db=db,
            event_data=AuditEventData(
                action_type=AuditAction.USER_LOGIN,
                actor_id=user.id,
                actor_email=user.email,
                success=False,
                error_detail="Account is inactive",
            ),
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive",
        )

    # Prepare JWT claims
    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
    }

    # Generate access and refresh tokens
    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)

    # Update the user's last login timestamp
    user.last_login_at = datetime.now(UTC)

    # Record successful login audit event
    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.USER_LOGIN,
            actor_id=user.id,
            actor_email=user.email,
            success=True,
        ),
        request=request,
    )

    await db.commit()

    return LoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=86400,
        user=UserResponse(
            id=str(user.id),
            email=user.email,
            role=user.role,
        ),
    )
