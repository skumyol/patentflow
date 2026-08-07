"""add deadline explainability columns

Revision ID: 5201f4f3649a
Revises: c7e2a1b09d44
Create Date: 2026-08-07 15:32:22.985444

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '5201f4f3649a'
down_revision: str | Sequence[str] | None = 'c7e2a1b09d44'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add explainability columns to deadlines (spec 023 / ADR-005).

    All nullable so existing rows are unaffected — old deadlines have
    rule_id = NULL, confidence = NULL, and keep their existing status.
    The deadlines table already has RLS (ADR-0004); no new policy needed.
    """
    op.add_column('deadlines', sa.Column('rule_id', sa.String(length=50), nullable=True))
    op.add_column('deadlines', sa.Column('basis_date', sa.Date(), nullable=True))
    op.add_column('deadlines', sa.Column('offset_days', sa.Integer(), nullable=True))
    op.add_column('deadlines', sa.Column('confidence', sa.String(length=20), nullable=True))
    op.add_column('deadlines', sa.Column('previous_due_date', sa.Date(), nullable=True))


def downgrade() -> None:
    """Remove explainability columns."""
    op.drop_column('deadlines', 'previous_due_date')
    op.drop_column('deadlines', 'confidence')
    op.drop_column('deadlines', 'offset_days')
    op.drop_column('deadlines', 'basis_date')
    op.drop_column('deadlines', 'rule_id')
