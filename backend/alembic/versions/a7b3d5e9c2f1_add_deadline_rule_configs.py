"""add deadline_rule_configs table

Revision ID: a7b3d5e9c2f1
Revises: f3a2c1e8b9d4
Create Date: 2026-08-08

Per-firm configurable deadline rules (spec 029). Replaces the hardcoded
RULES list in app/deadlines.py with DB-backed, tenant-scoped rows. Each
firm gets 5 default rules seeded on first access via the API.
"""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision = "a7b3d5e9c2f1"
down_revision = "f3a2c1e8b9d4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deadline_rule_configs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firm_id", UUID(as_uuid=True), sa.ForeignKey("firms.id"), nullable=False),
        sa.Column("rule_id", sa.String(50), nullable=False),
        sa.Column("action_keyword", sa.Text, nullable=False),
        sa.Column("offset_days", sa.Integer, nullable=False),
        sa.Column("basis", sa.String(30), nullable=False),
        sa.Column("legal_source", sa.Text, nullable=True),
        sa.Column("description_tr", sa.Text, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("firm_id", "rule_id", name="uq_deadline_rule_configs_firm_rule"),
    )

    # RLS policies (ADR-0004)
    op.execute(
        "ALTER TABLE deadline_rule_configs ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        "CREATE POLICY deadline_rule_configs_isolation ON deadline_rule_configs "
        "USING (firm_id = current_setting('app.firm_id')::uuid) "
        "WITH CHECK (firm_id = current_setting('app.firm_id')::uuid)"
    )
    # Migration role bypass: same pattern as all other tenant-scoped tables.
    op.execute(
        "ALTER TABLE deadline_rule_configs FORCE ROW LEVEL SECURITY"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS deadline_rule_configs_isolation ON deadline_rule_configs")
    op.drop_table("deadline_rule_configs")
