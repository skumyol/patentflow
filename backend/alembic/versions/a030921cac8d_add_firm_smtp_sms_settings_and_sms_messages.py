"""add firm smtp/sms settings and sms messages tables

Revision ID: a030921cac8d
Revises: 77b4251fe160
Create Date: 2026-08-08 10:00:00.000000

Implements ADR-0015 (per-firm SMTP credentials, HTML email) and
ADR-0016 (SMS via iletiMerkezi REST API). Adds three new tenant-scoped
tables with RLS, a phone column on users, and an html_body column on
emails.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a030921cac8d"
down_revision: str | Sequence[str] | None = "77b4251fe160"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_CLIENT = "NULLIF(current_setting('app.client_user_id', true), '')"
_FIRM_CLAUSE = "firm_id = current_setting('app.firm_id', true)::uuid"
_STAFF_ONLY = f"{_CLIENT} IS NULL"


def upgrade() -> None:
    # --- firm_smtp_settings (ADR-0015) ---
    op.create_table(
        "firm_smtp_settings",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("firm_id", sa.UUID(), nullable=False),
        sa.Column("smtp_host", sa.String(length=255), nullable=False),
        sa.Column("smtp_port", sa.Integer(), nullable=False, server_default="587"),
        sa.Column("smtp_user", sa.String(length=255), nullable=False),
        sa.Column("smtp_password", sa.Text(), nullable=False),
        sa.Column("smtp_from", sa.String(length=255), nullable=False),
        sa.Column("smtp_reply_to", sa.String(length=255), nullable=True),
        sa.Column("smtp_use_tls", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["firm_id"], ["firms.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("firm_id", name="uq_firm_smtp_settings_firm_id"),
    )
    op.execute("ALTER TABLE firm_smtp_settings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE firm_smtp_settings FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation_select ON firm_smtp_settings FOR SELECT "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_insert ON firm_smtp_settings FOR INSERT "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_update ON firm_smtp_settings FOR UPDATE "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY}) "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_delete ON firm_smtp_settings FOR DELETE "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
    )

    # --- sms_messages (ADR-0016) ---
    op.create_table(
        "sms_messages",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("firm_id", sa.UUID(), nullable=False),
        sa.Column("to_phone", sa.String(length=20), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("template_key", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("provider_message_id", sa.String(length=255), nullable=True),
        sa.Column("provider_error", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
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
        "ix_sms_messages_firm_id_created_at",
        "sms_messages",
        ["firm_id", sa.text("created_at DESC")],
    )
    op.execute("ALTER TABLE sms_messages ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sms_messages FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation_select ON sms_messages FOR SELECT "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_insert ON sms_messages FOR INSERT "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )

    # --- firm_sms_settings (ADR-0016) ---
    op.create_table(
        "firm_sms_settings",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("firm_id", sa.UUID(), nullable=False),
        sa.Column("api_key", sa.Text(), nullable=False),
        sa.Column("api_hash", sa.Text(), nullable=False),
        sa.Column("sender_id", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["firm_id"], ["firms.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("firm_id", name="uq_firm_sms_settings_firm_id"),
    )
    op.execute("ALTER TABLE firm_sms_settings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE firm_sms_settings FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation_select ON firm_sms_settings FOR SELECT "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_insert ON firm_sms_settings FOR INSERT "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_update ON firm_sms_settings FOR UPDATE "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY}) "
        f"WITH CHECK ({_FIRM_CLAUSE})"
    )
    op.execute(
        "CREATE POLICY tenant_isolation_delete ON firm_sms_settings FOR DELETE "
        f"USING ({_FIRM_CLAUSE} AND {_STAFF_ONLY})"
    )

    # --- users.phone (ADR-0016) ---
    op.add_column("users", sa.Column("phone", sa.String(length=20), nullable=True))

    # --- emails.html_body (ADR-0015) ---
    op.add_column("emails", sa.Column("html_body", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("emails", "html_body")
    op.drop_column("users", "phone")

    op.execute("DROP POLICY tenant_isolation_delete ON firm_sms_settings")
    op.execute("DROP POLICY tenant_isolation_update ON firm_sms_settings")
    op.execute("DROP POLICY tenant_isolation_insert ON firm_sms_settings")
    op.execute("DROP POLICY tenant_isolation_select ON firm_sms_settings")
    op.execute("ALTER TABLE firm_sms_settings NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE firm_sms_settings DISABLE ROW LEVEL SECURITY")
    op.drop_table("firm_sms_settings")

    op.execute("DROP POLICY tenant_isolation_insert ON sms_messages")
    op.execute("DROP POLICY tenant_isolation_select ON sms_messages")
    op.execute("ALTER TABLE sms_messages NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sms_messages DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_sms_messages_firm_id_created_at", table_name="sms_messages")
    op.drop_table("sms_messages")

    op.execute("DROP POLICY tenant_isolation_delete ON firm_smtp_settings")
    op.execute("DROP POLICY tenant_isolation_update ON firm_smtp_settings")
    op.execute("DROP POLICY tenant_isolation_insert ON firm_smtp_settings")
    op.execute("DROP POLICY tenant_isolation_select ON firm_smtp_settings")
    op.execute("ALTER TABLE firm_smtp_settings NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE firm_smtp_settings DISABLE ROW LEVEL SECURITY")
    op.drop_table("firm_smtp_settings")
