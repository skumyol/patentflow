"""Client portal: user roles, file ownership, and client-scoped RLS

Per spec 010-client-portal.md and ADR-0007. Adds the second access dimension
on top of ADR-0004's firm scoping: `app.client_user_id`, unset for staff
sessions (every policy short-circuits to today's behaviour) and set for
client sessions (files narrow to the ones they own; documents, drafts and
feedback disappear entirely).

Revision ID: a3f1c9d47b02
Revises: 5b27b14f76d3
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a3f1c9d47b02"
down_revision: str | None = "5b27b14f76d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# NULLIF(..., '') and not a bare current_setting: an empty string would reach
# ::uuid and raise, turning a mis-set session into a 500 rather than a denial.
# `true` as the second arg makes current_setting return NULL when the setting
# was never defined at all, instead of erroring.
_CLIENT = "NULLIF(current_setting('app.client_user_id', true), '')"

_FIRM_CLAUSE = "firm_id = current_setting('app.firm_id', true)::uuid"

# A staff session leaves app.client_user_id unset, so this is NULL, the OR
# short-circuits true, and the policy reduces to exactly the ADR-0004 one.
_CLIENT_OWNS_FILE = f"({_CLIENT} IS NULL OR client_user_id = {_CLIENT}::uuid)"

_CLIENT_OWNS_PARENT_FILE = (
    f"({_CLIENT} IS NULL OR file_id IN ("
    f"SELECT id FROM patent_files WHERE client_user_id = {_CLIENT}::uuid))"
)

# Blanket denial: unreviewed AI drafts and raw official correspondence are
# never a client's to read (ADR-002, ADR-0007).
_STAFF_ONLY = f"{_CLIENT} IS NULL"

_CLIENT_INVISIBLE_TABLES = ("documents", "ai_drafts", "user_feedback")


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.String(length=20),
            nullable=False,
            server_default="staff",
        ),
    )
    op.add_column(
        "patent_files",
        sa.Column("client_user_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "patent_files_client_user_id_fkey",
        "patent_files",
        "users",
        ["client_user_id"],
        ["id"],
    )
    # The deadlines policy below subqueries patent_files by this column on
    # every client read.
    op.create_index(
        "ix_patent_files_client_user_id", "patent_files", ["client_user_id"]
    )

    # Policies are replaced, not added to: a table can hold several permissive
    # policies and Postgres ORs them together, so leaving the old one in place
    # would let the firm-only rule grant back everything the new one restricts.
    op.execute("DROP POLICY tenant_isolation ON patent_files")
    op.execute(
        "CREATE POLICY tenant_isolation ON patent_files "
        f"USING ({_FIRM_CLAUSE} AND {_CLIENT_OWNS_FILE})"
    )

    op.execute("DROP POLICY tenant_isolation ON deadlines")
    op.execute(
        "CREATE POLICY tenant_isolation ON deadlines "
        f"USING ({_FIRM_CLAUSE} AND {_CLIENT_OWNS_PARENT_FILE})"
    )

    for table in _CLIENT_INVISIBLE_TABLES:
        op.execute(f"DROP POLICY tenant_isolation ON {table}")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
        )


def downgrade() -> None:
    for table in (*_CLIENT_INVISIBLE_TABLES, "deadlines", "patent_files"):
        op.execute(f"DROP POLICY tenant_isolation ON {table}")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} USING ({_FIRM_CLAUSE})"
        )

    op.drop_index("ix_patent_files_client_user_id", table_name="patent_files")
    op.drop_constraint(
        "patent_files_client_user_id_fkey", "patent_files", type_="foreignkey"
    )
    op.drop_column("patent_files", "client_user_id")
    op.drop_column("users", "role")
