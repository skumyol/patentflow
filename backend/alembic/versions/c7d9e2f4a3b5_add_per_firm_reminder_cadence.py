"""add per-firm reminder cadence columns to firms

Revision ID: c7d9e2f4a3b5
Revises: b5c8d1f3e2a4
Create Date: 2026-08-10

Per-firm reminder cadence (spec 038). Two new nullable TEXT columns on
firms for reminder_days and sms_reminder_levels. When NULL, the reminder
engine falls back to the global env-var defaults (settings.reminder_days
and settings.sms_reminder_levels). No backfill — NULL means "use global".
"""
import sqlalchemy as sa

from alembic import op

revision = "c7d9e2f4a3b5"
down_revision = "b5c8d1f3e2a4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("firms", sa.Column("reminder_days", sa.Text, nullable=True))
    op.add_column("firms", sa.Column("sms_reminder_levels", sa.Text, nullable=True))


def downgrade() -> None:
    op.drop_column("firms", "sms_reminder_levels")
    op.drop_column("firms", "reminder_days")
