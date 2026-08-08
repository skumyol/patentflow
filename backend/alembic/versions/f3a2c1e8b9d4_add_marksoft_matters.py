"""add marksoft_matters cache table and firms.marksoft_api_key

Revision ID: f3a2c1e8b9d4
Revises: b1e4f2a83c07
Create Date: 2026-08-09 12:00:00.000000

Implements ADR-0010 (Marksoft local connector) / spec 020. The
marksoft_matters table caches the customer's Marksoft matter list,
synced by the local connector agent. The ETEBS ingestion task consults
this cache when matching DOSYA_NO to existing matters.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f3a2c1e8b9d4"
down_revision: str | Sequence[str] | None = "b1e4f2a83c07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_CLIENT = "NULLIF(current_setting('app.client_user_id', true), '')"
_FIRM_CLAUSE = "firm_id = current_setting('app.firm_id', true)::uuid"
_STAFF_ONLY = f"{_CLIENT} IS NULL"


def upgrade() -> None:
    # Add marksoft_api_key column to firms (not tenant-scoped, no RLS needed).
    op.add_column("firms", sa.Column("marksoft_api_key", sa.Text(), nullable=True))

    op.create_table(
        "marksoft_matters",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("firm_id", sa.UUID(), nullable=False),
        sa.Column("application_no", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("applicant", sa.Text(), nullable=True),
        sa.Column("ip_type", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column(
            "raw_data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["firm_id"], ["firms.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "firm_id", "application_no", name="uq_marksoft_matters_firm_app_no"
        ),
    )
    op.execute("ALTER TABLE marksoft_matters ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE marksoft_matters FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation_select ON marksoft_matters FOR SELECT "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_insert ON marksoft_matters FOR INSERT "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_update ON marksoft_matters FOR UPDATE "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY}) "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_delete ON marksoft_matters FOR DELETE "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
    )


def downgrade() -> None:
    op.execute("DROP POLICY tenant_isolation_delete ON marksoft_matters")
    op.execute("DROP POLICY tenant_isolation_update ON marksoft_matters")
    op.execute("DROP POLICY tenant_isolation_insert ON marksoft_matters")
    op.execute("DROP POLICY tenant_isolation_select ON marksoft_matters")
    op.execute("ALTER TABLE marksoft_matters NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE marksoft_matters DISABLE ROW LEVEL SECURITY")
    op.drop_table("marksoft_matters")
    op.drop_column("firms", "marksoft_api_key")
