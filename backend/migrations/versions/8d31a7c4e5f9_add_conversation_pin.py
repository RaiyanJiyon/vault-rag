"""add pin state to saved conversations

Revision ID: 8d31a7c4e5f9
Revises: 4b8f0c1d2a73
Create Date: 2026-12-08 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8d31a7c4e5f9"
down_revision: str | Sequence[str] | None = "4b8f0c1d2a73"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("is_pinned", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("conversations", "is_pinned")
