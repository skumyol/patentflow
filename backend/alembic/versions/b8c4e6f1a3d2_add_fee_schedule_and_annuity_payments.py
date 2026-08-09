"""add fee_schedule_entries and annuity_payments tables

Revision ID: b8c4e6f1a3d2
Revises: a7b3d5e9c2f1
Create Date: 2026-08-09

Fee/renewal tracking (spec 030). Two new tables:

- fee_schedule_entries: global (not tenant-scoped, no RLS) — versioned
  TÜRKPATENT fee amounts keyed by fee_code with effective_from/effective_to.
  Seeded with the 2026 annuity tariff (years 3-20, tiered 270-3240 TRY).

- annuity_payments: tenant-scoped with RLS (ADR-0004) — records annuity
  payments per (file_id, annuity_year). One row per patent-year.
"""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision = "b8c4e6f1a3d2"
down_revision = "a7b3d5e9c2f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- fee_schedule_entries (global, no RLS) ---
    op.create_table(
        "fee_schedule_entries",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("fee_code", sa.String(20), nullable=False),
        sa.Column("description_tr", sa.Text, nullable=False),
        sa.Column("annuity_year", sa.Integer, nullable=True),
        sa.Column("base_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("vat_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("statutory_charge", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="TRY"),
        sa.Column("effective_from", sa.Date, nullable=False),
        sa.Column("effective_to", sa.Date, nullable=True),
        sa.Column("source_description", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("fee_code", "effective_from", name="uq_fee_schedule_code_effective"),
    )

    # --- annuity_payments (tenant-scoped, RLS) ---
    op.create_table(
        "annuity_payments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firm_id", UUID(as_uuid=True), sa.ForeignKey("firms.id"), nullable=False),
        sa.Column("file_id", UUID(as_uuid=True), sa.ForeignKey("patent_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("annuity_year", sa.Integer, nullable=False),
        sa.Column("due_date", sa.Date, nullable=False),
        sa.Column("paid_date", sa.Date, nullable=True),
        sa.Column("paid_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("is_grace_period", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("status", sa.String(20), nullable=False, server_default="unpaid"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("file_id", "annuity_year", name="uq_annuity_payments_file_year"),
    )

    op.execute(
        "ALTER TABLE annuity_payments ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        "CREATE POLICY annuity_payments_isolation ON annuity_payments "
        "USING (firm_id = current_setting('app.firm_id')::uuid) "
        "WITH CHECK (firm_id = current_setting('app.firm_id')::uuid)"
    )
    op.execute(
        "ALTER TABLE annuity_payments FORCE ROW LEVEL SECURITY"
    )

    # --- Seed 2026 annuity fee tariff ---
    # TÜRKPATENT 2026 Ücret Tarifesi, published in the Official Gazette
    # on 31 Dec 2025, effective 1 Jan 2026. Annuity tiers:
    #   years 1-3:  270 TRY/year
    #   years 4-6:  540 TRY/year
    #   years 7-9:  810 TRY/year
    #   years 10-12: 1,620 TRY/year
    #   years 13-15: 2,160 TRY/year
    #   years 16-20: 3,240 TRY/year
    # Years 1-2 have no annuity; years 3-20 are the 18 payable annuities.
    # Fee codes follow TÜRKPATENT's convention: 01.01.NN for year N annuity.
    source = "2026 Ücret Tarifesi, Resmi Gazete 31 Dec 2025"
    fee_tiers = [
        (3, 270.00, "3. yıl yıllık ücret"),
        (4, 540.00, "4. yıl yıllık ücret"),
        (5, 540.00, "5. yıl yıllık ücret"),
        (6, 540.00, "6. yıl yıllık ücret"),
        (7, 810.00, "7. yıl yıllık ücret"),
        (8, 810.00, "8. yıl yıllık ücret"),
        (9, 810.00, "9. yıl yıllık ücret"),
        (10, 1620.00, "10. yıl yıllık ücret"),
        (11, 1620.00, "11. yıl yıllık ücret"),
        (12, 1620.00, "12. yıl yıllık ücret"),
        (13, 2160.00, "13. yıl yıllık ücret"),
        (14, 2160.00, "14. yıl yıllık ücret"),
        (15, 2160.00, "15. yıl yıllık ücret"),
        (16, 3240.00, "16. yıl yıllık ücret"),
        (17, 3240.00, "17. yıl yıllık ücret"),
        (18, 3240.00, "18. yıl yıllık ücret"),
        (19, 3240.00, "19. yıl yıllık ücret"),
        (20, 3240.00, "20. yıl yıllık ücret"),
    ]
    for year, amount, desc in fee_tiers:
        fee_code = f"01.01.{year:02d}"
        op.execute(
            sa.text(
                "INSERT INTO fee_schedule_entries "
                "(fee_code, description_tr, annuity_year, base_amount, "
                " vat_amount, statutory_charge, total_amount, currency, "
                " effective_from, effective_to, source_description) "
                "VALUES (:code, :desc, :year, :amount, 0, 0, :amount, 'TRY', "
                "        '2026-01-01', NULL, :source)"
            ).bindparams(
                code=fee_code, desc=desc, year=year,
                amount=amount, source=source,
            )
        )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS annuity_payments_isolation ON annuity_payments")
    op.drop_table("annuity_payments")
    op.drop_table("fee_schedule_entries")
