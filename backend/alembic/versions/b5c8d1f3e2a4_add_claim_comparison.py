"""add claim_comparisons and claim_comparison_elements tables

Revision ID: b5c8d1f3e2a4
Revises: a4b7c9e2d1f3
Create Date: 2026-08-10

Claim comparison assistant (spec 035). Two new tenant-scoped tables
with RLS for tracking LLM-based claim-vs-prior-art element-by-element
comparison charts.
"""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision = "b5c8d1f3e2a4"
down_revision = "a4b7c9e2d1f3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "claim_comparisons",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firm_id", UUID(as_uuid=True), sa.ForeignKey("firms.id"), nullable=False),
        sa.Column("file_id", UUID(as_uuid=True), sa.ForeignKey("patent_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_text", sa.Text, nullable=False),
        sa.Column("prior_art_document_id", UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_label", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("model_used", sa.String(100), nullable=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_index("ix_claim_comparisons_firm_id", "claim_comparisons", ["firm_id"])
    op.create_index("ix_claim_comparisons_file_id", "claim_comparisons", ["file_id"])

    op.create_table(
        "claim_comparison_elements",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firm_id", UUID(as_uuid=True), sa.ForeignKey("firms.id"), nullable=False),
        sa.Column("comparison_id", UUID(as_uuid=True), sa.ForeignKey("claim_comparisons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("element_text", sa.Text, nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False, server_default="0"),
        sa.Column("verdict", sa.String(20), nullable=False),
        sa.Column("confidence", sa.String(10), nullable=False),
        sa.Column("source_snippet", sa.Text, nullable=True),
        sa.Column("reasoning", sa.Text, nullable=True),
        sa.Column("argument_opportunity", sa.Text, nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_index("ix_claim_comparison_elements_firm_id", "claim_comparison_elements", ["firm_id"])
    op.create_index("ix_claim_comparison_elements_comparison_id", "claim_comparison_elements", ["comparison_id"])

    for table in ("claim_comparisons", "claim_comparison_elements"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_isolation ON {table} "
            f"USING (firm_id = current_setting('app.firm_id')::uuid) "
            f"WITH CHECK (firm_id = current_setting('app.firm_id')::uuid)"
        )
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in ("claim_comparison_elements", "claim_comparisons"):
        op.execute(f"DROP POLICY IF EXISTS {table}_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.drop_index("ix_claim_comparison_elements_comparison_id", table_name="claim_comparison_elements")
    op.drop_index("ix_claim_comparison_elements_firm_id", table_name="claim_comparison_elements")
    op.drop_table("claim_comparison_elements")
    op.drop_index("ix_claim_comparisons_file_id", table_name="claim_comparisons")
    op.drop_index("ix_claim_comparisons_firm_id", table_name="claim_comparisons")
    op.drop_table("claim_comparisons")
