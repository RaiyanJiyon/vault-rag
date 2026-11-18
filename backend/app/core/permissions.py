from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.models.user import User


def require_role(*allowed_roles: str) -> Callable:
    """
    Dependency function to enforce role-based access control.

    Args:
        *allowed_roles (str): Roles that are allowed to access the endpoint
    """

    async def role_checker(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource",
            )

        return current_user

    return role_checker


async def require_admin(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """
    Dependency function to enforce admin role access control.

    Args:
        current_user (User): The currently authenticated user.

    Raises:
        HTTPException: If the user does not have the admin role.
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )

    return current_user


AdminUser = Annotated[
    User,
    Depends(require_admin),
]
