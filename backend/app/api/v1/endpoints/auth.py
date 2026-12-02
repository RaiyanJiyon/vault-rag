import asyncio
import secrets
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import CurrentUser, bearer_scheme, extract_access_token
from app.core.rate_limit import login_rate_limiter
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    hash_password,
    needs_rehash,
    revoke_token_jti,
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


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    """Attach HttpOnly JWT cookies and readable double-submit CSRF token cookie."""
    secure = settings.use_secure_cookies
    samesite = settings.cookie_samesite
    access_max_age = settings.access_token_expire_minutes * 60
    refresh_max_age = settings.refresh_token_expire_days * 86400
    csrf_token = secrets.token_urlsafe(32)

    response.set_cookie(
        key=settings.access_cookie_name,
        value=access_token,
        max_age=access_max_age,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path="/api/v1",
    )
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        max_age=refresh_max_age,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        max_age=refresh_max_age,
        httponly=False,  # Readable by frontend JS for X-CSRF-Token double-submit header
        secure=secure,
        samesite=samesite,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    """Clear authentication and CSRF cookies using matching paths."""
    secure = settings.use_secure_cookies
    samesite = settings.cookie_samesite

    response.delete_cookie(
        key=settings.access_cookie_name,
        path="/api/v1",
        secure=secure,
        samesite=samesite,
        httponly=True,
    )
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path="/api/v1/auth",
        secure=secure,
        samesite=samesite,
        httponly=True,
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        path="/",
        secure=secure,
        samesite=samesite,
        httponly=False,
    )


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(login_rate_limiter)],
)
async def login(
    login_data: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LoginResponse:
    """Authenticate user with Argon2id and issue HttpOnly access/refresh cookies + CSRF cookie."""
    normalized_email = str(login_data.email).strip().lower()
    result = await db.execute(select(User).where(User.email == normalized_email))
    user = result.scalar_one_or_none()

    # Always run constant-time password verification to avoid email-enumeration timing side channels
    target_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_ok = await asyncio.to_thread(verify_password, login_data.password, target_hash)

    if user is None or not password_ok:
        await record_audit_event(
            db=db,
            event_data=AuditEventData(
                action_type=AuditAction.USER_LOGIN,
                actor_email=normalized_email,
                success=False,
                error_detail="Invalid credentials",
            ),
            request=request,
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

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
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if needs_rehash(user.password_hash):
        user.password_hash = await asyncio.to_thread(hash_password, login_data.password)

    access_claims = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
    }
    refresh_claims = {"sub": str(user.id)}

    access_token = create_access_token(access_claims)
    refresh_token = create_refresh_token(refresh_claims)
    user.last_login_at = datetime.now(UTC)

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

    _set_auth_cookies(response, access_token, refresh_token)

    return LoginResponse(
        token_type="bearer",  # noqa: S106
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/refresh",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
)
async def refresh_session(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LoginResponse:
    """Rotate refresh and access HttpOnly cookies using the current refresh cookie."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired refresh token",
    )

    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    if not refresh_token:
        raise unauthorized

    payload = decode_refresh_token(refresh_token)
    if payload is None:
        raise unauthorized

    try:
        user_id = uuid.UUID(str(payload.get("sub")))
    except ValueError:
        raise unauthorized from None

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        _clear_auth_cookies(response)
        raise unauthorized

    # Rotate: revoke consumed refresh jti before issuing new tokens
    revoke_token_jti(payload.get("jti"), payload.get("exp"))

    new_access = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})
    new_refresh = create_refresh_token({"sub": str(user.id)})
    _set_auth_cookies(response, new_access, new_refresh)

    return LoginResponse(
        token_type="bearer",  # noqa: S106
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def logout(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """Revoke active access/refresh tokens (when present), log audit event, and clear auth cookies."""
    response = Response(status_code=status.HTTP_204_NO_CONTENT)

    actor_id: uuid.UUID | None = None
    actor_email: str | None = None

    credentials = await bearer_scheme(request)
    access_token = extract_access_token(request, credentials)
    if access_token:
        access_payload = decode_access_token(access_token)
        if access_payload:
            revoke_token_jti(access_payload.get("jti"), access_payload.get("exp"))
            try:
                actor_id = uuid.UUID(str(access_payload.get("sub")))
            except ValueError:
                actor_id = None
            raw_email = access_payload.get("email")
            if isinstance(raw_email, str):
                actor_email = raw_email

    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    if refresh_token:
        refresh_payload = decode_refresh_token(refresh_token)
        if refresh_payload:
            revoke_token_jti(refresh_payload.get("jti"), refresh_payload.get("exp"))
            if actor_id is None:
                try:
                    actor_id = uuid.UUID(str(refresh_payload.get("sub")))
                except ValueError:
                    actor_id = None

    if actor_id is not None or actor_email is not None:
        await record_audit_event(
            db=db,
            event_data=AuditEventData(
                action_type=AuditAction.USER_LOGOUT,
                actor_id=actor_id,
                actor_email=actor_email,
                success=True,
            ),
            request=request,
        )
        await db.commit()

    _clear_auth_cookies(response)
    return response


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
async def get_me(current_user: CurrentUser) -> UserResponse:
    """Return authoritative authenticated user profile."""
    return UserResponse.model_validate(current_user)
