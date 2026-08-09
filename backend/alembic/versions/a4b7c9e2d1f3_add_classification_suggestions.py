"""add classification_suggestions table and patent_files classification columns

Revision ID: a4b7c9e2d1f3
Revises: e2b7c9d4f6a8
Create Date: 2026-08-10

CPC/IPC classification suggestion (spec 034). New tenant-scoped table
with RLS for tracking LLM-suggested classification codes and their
review status. Also adds ipc_classes and cpc_classes JSONB columns to
patent_files for storing the accepted (human-reviewed) codes.
"""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision = "a4b7c9e2d1f3"
down_revision = "e2b7c9d4f6a8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "classification_suggestions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firm_id", UUID(as_uuid=True), sa.ForeignKey("firms.id"), nullable=False),
        sa.Column("file_id", UUID(as_uuid=True), sa.ForeignKey("patent_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scheme", sa.String(10), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("code_title", sa.Text, nullable=True),
        sa.Column("reasoning", sa.Text, nullable=True),
        sa.Column("confidence", sa.String(10), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("model_used", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
    )

    op.create_index("ix_classification_suggestions_firm_id", "classification_suggestions", ["firm_id"])
    op.create_index("ix_classification_suggestions_file_id", "classification_suggestions", ["file_id"])

    # RLS policy — same pattern as all tenant tables (ADR-0004)
    op.execute("ALTER TABLE classification_suggestions ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY classification_suggestions_isolation ON classification_suggestions "
        "USING (firm_id = current_setting('app.firm_id')::uuid) "
        "WITH CHECK (firm_id = current_setting('app.firm_id')::uuid)"
    )
    op.execute("ALTER TABLE classification_suggestions FORCE ROW LEVEL SECURITY")

    # Add classification columns to patent_files
    op.add_column("patent_files", sa.Column("ipc_classes", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")))
    op.add_column("patent_files", sa.Column("cpc_classes", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")))


def downgrade() -> None:
    op.drop_column("patent_files", "cpc_classes")
    op.drop_column("patent_files", "ipc_classes")

    op.execute("DROP POLICY IF EXISTS classification_suggestions_isolation ON classification_suggestions")
    op.execute("ALTER TABLE classification_suggestions NO FORCE ROW LEVEL SECURITY")
    op.drop_index("ix_classification_suggestions_file_id", table_name="classification_suggestions")
    op.drop_index("ix_classification_suggestions_firm_id", table_name="classification_suggestions")
    op.drop_table("classification_suggestions")
