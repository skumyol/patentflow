"""add external_ai_allowed to firms

Revision ID: 3736c27b1f88
Revises: c7d9e2f4a3b5
Create Date: 2026-08-10 20:22:21.276961

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '3736c27b1f88'
down_revision: str | Sequence[str] | None = 'c7d9e2f4a3b5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add external_ai_allowed column to firms (spec 033 prior-art search)."""
    op.add_column(
        "firms",
        sa.Column(
            "external_ai_allowed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    """Remove external_ai_allowed column from firms."""
    op.drop_column("firms", "external_ai_allowed")
