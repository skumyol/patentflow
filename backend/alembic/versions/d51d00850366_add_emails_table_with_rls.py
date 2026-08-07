"""add emails table with rls

Revision ID: d51d00850366
Revises: 0eb87ef11d16
Create Date: 2026-08-07 15:50:43.251155

Implements spec 020 (outbound email infrastructure). The emails table is
tenant-scoped via firm_id and covered by RLS (ADR-0004), same pattern as
audit_events (staff-only SELECT + firm-only INSERT).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "d51d00850366"
down_revision: str | Sequence[str] | None = "0eb87ef11d16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Same staff-only clause ADR-0007 uses for documents/ai_drafts/audit_events:
# a client session has app.client_user_id set, so this is NULL only for
# staff, and the AND short-circuits to denial for any client.
_CLIENT = "NULLIF(current_setting('app.client_user_id', true), '')"
_FIRM_CLAUSE = "firm_id = current_setting('app.firm_id', true)::uuid"
_STAFF_ONLY = f"{_CLIENT} IS NULL"


def upgrade() -> None:
    op.create_table(
        "emails",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("firm_id", sa.UUID(), nullable=False),
        sa.Column("to_address", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("template_key", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("smtp_message_id", sa.String(length=255), nullable=True),
        sa.Column("smtp_error", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["firm_id"], ["firms.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_emails_firm_id_created_at",
        "emails",
        ["firm_id", sa.text("created_at DESC")],
    )

    op.execute("ALTER TABLE emails ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE emails FORCE ROW LEVEL SECURITY")
    # Same split-policy pattern as audit_events: SELECT is staff-only,
    # INSERT is firm-only. This avoids the INSERT ... RETURNING issue
    # where PostgreSQL checks the SELECT policy's USING clause on
    # returned rows.
    op.execute(
        "CREATE POLICY tenant_isolation_select ON emails FOR SELECT "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_insert ON emails FOR INSERT "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )


def downgrade() -> None:
    op.execute("DROP POLICY tenant_isolation_insert ON emails")
    op.execute("DROP POLICY tenant_isolation_select ON emails")
    op.execute("ALTER TABLE emails NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE emails DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_emails_firm_id_created_at", table_name="emails")
    op.drop_table("emails")
