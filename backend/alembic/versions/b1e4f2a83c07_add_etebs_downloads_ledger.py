"""add etebs_downloads ledger table

Revision ID: b1e4f2a83c07
Revises: a030921cac8d
Create Date: 2026-08-09 10:00:00.000000

Implements ADR-0012 (ETEBS one-download safety). TÜRKPATENT's
DOWNLOAD_DOCUMENT endpoint can be called only once per evrak (error 005
on re-download), so the ingest pipeline persists a per-evrak ledger row
— plus the raw PDF bytes in object storage — before any parsing. This
supersedes spec 019's "no new tenant-scoped tables" non-goal, as
documented in the ADR.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b1e4f2a83c07"
down_revision: str | Sequence[str] | None = "a030921cac8d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_CLIENT = "NULLIF(current_setting('app.client_user_id', true), '')"
_FIRM_CLAUSE = "firm_id = current_setting('app.firm_id', true)::uuid"
_STAFF_ONLY = f"{_CLIENT} IS NULL"


def upgrade() -> None:
    op.create_table(
        "etebs_downloads",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("firm_id", sa.UUID(), nullable=False),
        sa.Column("evrak_no", sa.Text(), nullable=False),
        sa.Column("dosya_no", sa.Text(), nullable=False),
        # Nullable: status='failed' rows (e.g. 005 with no local copy)
        # never got bytes.
        sa.Column("raw_storage_key", sa.Text(), nullable=True),
        sa.Column("raw_response_hash", sa.Text(), nullable=True),
        sa.Column("downloaded_at", sa.DateTime(timezone=True), nullable=True),
        # downloaded | processed | failed
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default="downloaded"
        ),
        sa.Column(
            "source_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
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
            "firm_id", "evrak_no", name="uq_etebs_downloads_firm_evrak"
        ),
    )
    op.execute("ALTER TABLE etebs_downloads ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE etebs_downloads FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation_select ON etebs_downloads FOR SELECT "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_insert ON etebs_downloads FOR INSERT "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )
    # UPDATE needed for the status transitions downloaded → processed/failed.
    op.execute(
        "CREATE POLICY tenant_isolation_update ON etebs_downloads FOR UPDATE "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY}) "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )


def downgrade() -> None:
    op.execute("DROP POLICY tenant_isolation_update ON etebs_downloads")
    op.execute("DROP POLICY tenant_isolation_insert ON etebs_downloads")
    op.execute("DROP POLICY tenant_isolation_select ON etebs_downloads")
    op.execute("ALTER TABLE etebs_downloads NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE etebs_downloads DISABLE ROW LEVEL SECURITY")
    op.drop_table("etebs_downloads")
