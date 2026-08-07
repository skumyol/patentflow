"""audit_events table + staff-only RLS policy

Per spec 014-audit-logs.md. Append-only audit trail: one row per successful
mutation, tenant-scoped and client-invisible (the same `firm_id AND
staff-only` policy shape ADR-0007 defines for documents/drafts/feedback). No
new ADR -- the access model is the one ADR-0007 already established for
staff-only tables.

Revision ID: c7e2a1b09d44
Revises: a3f1c9d47b02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c7e2a1b09d44"
down_revision: str | None = "a3f1c9d47b02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Same staff-only clause ADR-0007 uses for documents/ai_drafts/user_feedback:
# a client session has app.client_user_id set, so this is NULL only for
# staff, and the AND short-circuits to denial for any client.
_CLIENT = "NULLIF(current_setting('app.client_user_id', true), '')"
_FIRM_CLAUSE = "firm_id = current_setting('app.firm_id', true)::uuid"
_STAFF_ONLY = f"{_CLIENT} IS NULL"


def upgrade() -> None:
    op.create_table(
        "audit_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("firm_id", sa.UUID(), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("target_type", sa.String(length=50), nullable=False),
        sa.Column("target_id", sa.UUID(), nullable=True),
        sa.Column(
            "metadata",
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
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["firm_id"], ["firms.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_audit_events_firm_id_created_at",
        "audit_events",
        ["firm_id", sa.text("created_at DESC")],
    )

    op.execute("ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_events FORCE ROW LEVEL SECURITY")
    # Two separate policies, not one cmd=* policy, because of INSERT ...
    # RETURNING. A single policy with USING (staff-only) + WITH CHECK (firm
    # only) would deny a client's INSERT ... RETURNING: PostgreSQL checks
    # the RETURNING rows against the USING clause too, so a client
    # changing their own password (spec 011) and writing a password.change
    # audit row would be denied by the staff-only USING on the RETURNING
    # read. Splitting into FOR SELECT (staff-only) and FOR INSERT (firm
    # only, WITH CHECK) means INSERT ... RETURNING checks only the INSERT
    # policy's WITH CHECK, not the SELECT policy's USING.
    op.execute(
        "CREATE POLICY tenant_isolation_select ON audit_events FOR SELECT "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_insert ON audit_events FOR INSERT "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )


def downgrade() -> None:
    op.execute("DROP POLICY tenant_isolation_insert ON audit_events")
    op.execute("DROP POLICY tenant_isolation_select ON audit_events")
    op.execute("ALTER TABLE audit_events NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_events DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_audit_events_firm_id_created_at", table_name="audit_events")
    op.drop_table("audit_events")
