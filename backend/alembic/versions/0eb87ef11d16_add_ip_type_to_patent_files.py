"""add ip_type to patent_files

Revision ID: 0eb87ef11d16
Revises: 5201f4f3649a
Create Date: 2026-08-07 15:42:50.929202

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0eb87ef11d16'
down_revision: str | Sequence[str] | None = '5201f4f3649a'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable ip_type column to patent_files (ADR-0008)."""
    op.add_column("patent_files", sa.Column("ip_type", sa.String(20), nullable=True))


def downgrade() -> None:
    """Drop ip_type column from patent_files."""
    op.drop_column("patent_files", "ip_type")
