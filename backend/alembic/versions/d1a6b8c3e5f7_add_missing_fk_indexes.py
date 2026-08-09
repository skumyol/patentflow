"""add missing indexes on foreign key columns

Revision ID: d1a6b8c3e5f7
Revises: c9d5f7a2b4e3
Create Date: 2026-08-09

Tech debt fix: the initial schema and several later migrations created
FK constraints without corresponding indexes. Every tenant-scoped query
filters by firm_id (RLS), and child-table queries filter by file_id —
without indexes these are full table scans.

This migration adds:
- firm_id indexes on all tenant-scoped tables that lack one
- file_id indexes on child tables (deadlines, documents, ai_drafts,
  annuity_payments, epats_checklists, epats_checklist_items, user_feedback)
- Other frequently-queried FK indexes (checklist_id, draft_id, etc.)

Tables that already had indexes (audit_events, emails, sms_messages,
patent_files.client_user_id) are not re-indexed.
"""
from alembic import op

revision = "d1a6b8c3e5f7"
down_revision = "c9d5f7a2b4e3"
branch_labels = None
depends_on = None


# (table, column) pairs for indexes to create.
# firm_id indexes: every RLS query filters on this column.
# file_id indexes: child-table queries (file detail, annuities, etc.).
# Other FKs: frequently joined or filtered.
_INDEXES = [
    # firm_id — RLS policy column, used in every tenant query
    ("patent_files", "firm_id"),
    ("users", "firm_id"),
    ("deadlines", "firm_id"),
    ("documents", "firm_id"),
    ("ai_drafts", "firm_id"),
    ("annuity_payments", "firm_id"),
    ("epats_checklists", "firm_id"),
    ("epats_checklist_items", "firm_id"),
    ("user_feedback", "firm_id"),
    # file_id — child-table queries by file
    ("deadlines", "file_id"),
    ("documents", "file_id"),
    ("ai_drafts", "file_id"),
    ("annuity_payments", "file_id"),
    ("epats_checklists", "file_id"),
    ("user_feedback", "file_id"),
    # Other frequently-queried FKs
    ("epats_checklist_items", "checklist_id"),
    ("ai_drafts", "created_by"),
    ("documents", "uploaded_by"),
    ("user_feedback", "draft_id"),
    ("user_feedback", "user_id"),
    ("patent_files", "responsible_user_id"),
]


def upgrade() -> None:
    for table, column in _INDEXES:
        index_name = f"ix_{table}_{column}"
        op.execute(
            f"CREATE INDEX IF NOT EXISTS {index_name} "
            f"ON {table} ({column})"
        )


def downgrade() -> None:
    for table, column in reversed(_INDEXES):
        index_name = f"ix_{table}_{column}"
        op.execute(f"DROP INDEX IF EXISTS {index_name}")
