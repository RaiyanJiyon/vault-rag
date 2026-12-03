"""Small administrative commands for a freshly installed VaultRAG instance."""

import asyncio
import getpass
import sys

from pydantic import ValidationError
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal, close_db
from app.core.security import hash_password
from app.models.user import User
from app.schemas.user import UserCreate


async def create_initial_admin() -> int:
    """Create the first admin only when the database has no users."""
    email = input("Admin email: ").strip().lower()
    password = getpass.getpass("Admin password (min. 8 characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 1

    try:
        account = UserCreate(email=email, password=password, role="admin")
    except ValidationError:
        print("Invalid email or password. Use a valid email and a password of at least 8 characters.", file=sys.stderr)
        return 1

    async with AsyncSessionLocal() as db:
        user_count = await db.scalar(select(func.count()).select_from(User))
        if user_count:
            print("Admin bootstrap is only available while the users table is empty.", file=sys.stderr)
            return 1

        db.add(User(email=str(account.email), password_hash=hash_password(account.password), role="admin", is_active=True))
        await db.commit()

    print(f"Initial admin created: {account.email}")
    return 0


async def main() -> int:
    try:
        if sys.argv[1:] != ["create-admin"]:
            print("Usage: python -m app.cli create-admin", file=sys.stderr)
            return 2
        return await create_initial_admin()
    finally:
        await close_db()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
