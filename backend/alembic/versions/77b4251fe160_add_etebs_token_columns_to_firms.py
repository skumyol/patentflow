"""add etebs token columns to firms

Revision ID: 77b4251fe160
Revises: d51d00850366
Create Date: 2026-08-07 16:10:00.000000

Implements spec 025 (ETEBS token-paste + tebliğ dashboard). Adds per-firm
ETEBS token storage so the operator can paste today's 24h token from the
UI instead of relying on a global env var. The env var fallback remains
for pilot compatibility (spec 025 resolved question 3).

`firms` is not a tenant-scoped table (it IS the tenant root), so no RLS
policy changes — the columns are readable/writable only by the firm's
own staff via the endpoints.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "77b4251fe160"
down_revision: str | Sequence[str] | None = "d51d00850366"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("firms", sa.Column("etebs_token", sa.Text(), nullable=True))
    op.add_column(
        "firms",
        sa.Column("etebs_token_set_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("firms", "etebs_token_set_at")
    op.drop_column("firms", "etebs_token")
