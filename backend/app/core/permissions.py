from enum import StrEnum
from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.models.user import User


class UserRole(StrEnum):
    ADMIN = "admin"
    HR_MANAGER = "hr_manager"
    USER = "user"


# Department-level isolation map enforced across PostgreSQL, Qdrant, and Elasticsearch.
# None means unrestricted access across all departments.
ROLE_ALLOWED_DEPARTMENTS: dict[str, list[str] | None] = {
    UserRole.ADMIN: None,
    UserRole.HR_MANAGER: ["HR", "General", "Engineering", "Operations"],
    UserRole.USER: ["General", "Engineering", "Operations"],
}


def get_allowed_departments(user: User) -> list[str] | None:
    """
    Return the list of document `tags['department']` values a user is authorized
    to query and list, or None if the user has unrestricted access (admin).
    Defaults fail-closed to standard user departments for unknown roles.
    """
    if user.role in ROLE_ALLOWED_DEPARTMENTS:
        return ROLE_ALLOWED_DEPARTMENTS[user.role]
    return ROLE_ALLOWED_DEPARTMENTS[UserRole.USER]


class RequireRole:
    """Callable RBAC dependency enforcing that `current_user.role` is in `allowed_roles`."""

    def __init__(self, *allowed_roles: str | UserRole) -> None:
        if not allowed_roles:
            raise ValueError("At least one allowed role must be specified")
        self.allowed_roles = frozenset(str(r) for r in allowed_roles)

    async def __call__(
        self,
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if current_user.role not in self.allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource",
            )
        return current_user


def require_role(*allowed_roles: str | UserRole) -> RequireRole:
    """Dependency factory to enforce role-based access control."""
    return RequireRole(*allowed_roles)


async def require_admin(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Dependency enforcing admin role access control."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )
    return current_user


AdminUser = Annotated[
    User,
    Depends(require_admin),
]
