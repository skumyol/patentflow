"""add epats_checklists and epats_checklist_items tables

Revision ID: c9d5f7a2b4e3
Revises: b8c4e6f1a3d2
Create Date: 2026-08-09

EPATS workflow helper (spec 031). Two new tenant-scoped tables with RLS:
- epats_checklists: per-matter EPATS action tracking (preparing/filed/cancelled)
- epats_checklist_items: individual checklist items within a checklist
"""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision = "c9d5f7a2b4e3"
down_revision = "b8c4e6f1a3d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "epats_checklists",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firm_id", UUID(as_uuid=True), sa.ForeignKey("firms.id"), nullable=False),
        sa.Column("file_id", UUID(as_uuid=True), sa.ForeignKey("patent_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action_type", sa.String(50), nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="preparing"),
        sa.Column("filed_date", sa.Date, nullable=True),
        sa.Column("filed_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("receipt_document_id", UUID(as_uuid=True), sa.ForeignKey("documents.id"), nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "epats_checklist_items",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firm_id", UUID(as_uuid=True), sa.ForeignKey("firms.id"), nullable=False),
        sa.Column("checklist_id", UUID(as_uuid=True), sa.ForeignKey("epats_checklists.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label", sa.Text, nullable=False),
        sa.Column("is_checked", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sort_order", sa.Integer, nullable=False, server_default="0"),
    )

    for table in ("epats_checklists", "epats_checklist_items"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_isolation ON {table} "
            f"USING (firm_id = current_setting('app.firm_id')::uuid) "
            f"WITH CHECK (firm_id = current_setting('app.firm_id')::uuid)"
        )
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in ("epats_checklist_items", "epats_checklists"):
        op.execute(f"DROP POLICY IF EXISTS {table}_isolation ON {table}")
    op.drop_table("epats_checklist_items")
    op.drop_table("epats_checklists")
