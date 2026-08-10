import uuid
from datetime import UTC, date, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Firm(Base):
    __tablename__ = "firms"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Per-firm ETEBS token (spec 025). The operator pastes today's 24h
    # token from the UI. Falls back to settings.etebs_token env var when
    # NULL (pilot compatibility). Never returned to the frontend after set.
    etebs_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    etebs_token_set_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Per-firm API key for the Marksoft local connector (ADR-0010 / spec 026).
    # The connector sends this in the X-Firm-API-Key header; the VPS resolves
    # the firm from the key and sets app.firm_id for RLS. Nullable — not every
    # firm uses Marksoft.
    marksoft_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Per-firm reminder cadence (spec 038). When NULL, falls back to the
    # global settings.reminder_days / settings.sms_reminder_levels env vars.
    # Comma-separated day values, same format as the env vars.
    reminder_days: Mapped[str | None] = mapped_column(Text, nullable=True)
    sms_reminder_levels: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Per-firm toggle for external AI (LLM keyword extraction, embeddings,
    # novelty risk summary) in prior-art search (spec 033). When False or
    # NULL, prior-art search falls back to simple keyword extraction without
    # calling OpenRouter or generating embeddings.
    external_ai_allowed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"), default=False
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # 'staff' | 'client' -- read from here on every request rather than carried
    # in the JWT, so a downgraded role takes effect immediately (ADR-0007).
    role: Mapped[str] = mapped_column(
        String(20), default="staff", server_default="staff"
    )
    # Phone number for SMS reminders (ADR-0016). Nullable — not every staff
    # user has one, and SMS is only sent to those who do.
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PatentFile(Base):
    __tablename__ = "patent_files"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    application_no: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(50), default="active", server_default="active"
    )
    filing_date: Mapped[date | None] = mapped_column(Date)
    priority_date: Mapped[date | None] = mapped_column(Date)
    applicant: Mapped[str | None] = mapped_column(Text)
    inventor: Mapped[str | None] = mapped_column(Text)
    # IP matter type (ADR-0008): patent | trademark | design | utility_model.
    # Nullable — existing rows and CSV imports without a type column stay NULL.
    # No CHECK constraint: TÜRKPATENT's IP type set is open.
    ip_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    # The applicant's portal login, if they have one. NULL = no client can see
    # this file, which is the default and the safe direction (ADR-0007).
    client_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    # Accepted (human-reviewed) classification codes (spec 034).
    # Populated when the attorney accepts a ClassificationSuggestion.
    ipc_classes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    cpc_classes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_type: Mapped[str] = mapped_column(String(50), nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    upload_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    processed_status: Mapped[str] = mapped_column(
        String(50), default="pending", server_default="pending"
    )
    processing_error: Mapped[str | None] = mapped_column(Text)
    ocr_text: Mapped[str | None] = mapped_column(Text)
    extracted_data: Mapped[dict] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )
    extracted_data_version: Mapped[int] = mapped_column(
        SmallInteger, default=1, server_default="1"
    )


class Deadline(Base):
    __tablename__ = "deadlines"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    deadline_type: Mapped[str] = mapped_column(String(50), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(50), default="pending", server_default="pending"
    )
    reminder_sent: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Explainability columns (spec 023 / ADR-005). All nullable so existing
    # rows are unaffected — old deadlines have rule_id = NULL, confidence =
    # NULL, and keep their existing status.
    rule_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    basis_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    offset_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(20), nullable=True)
    previous_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class AIDraft(Base):
    __tablename__ = "ai_drafts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    template_name: Mapped[str] = mapped_column(String(50), nullable=False)
    input_params: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    output_text: Mapped[str | None] = mapped_column(Text)
    model_used: Mapped[str | None] = mapped_column(String(100))
    token_usage: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(
        String(50), default="pending", server_default="pending"
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Deliberately no `user_feedback` column here -- see docs/specs/005-ai-drafts.md.
    # Feedback lives only in UserFeedback; a duplicate column here would drift
    # out of sync with it.


class UserFeedback(Base):
    __tablename__ = "user_feedback"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patent_files.id", ondelete="CASCADE")
    )
    draft_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ai_drafts.id", ondelete="CASCADE")
    )
    rating: Mapped[int | None] = mapped_column(Integer)
    time_saved_minutes: Mapped[int | None] = mapped_column(Integer)
    would_use_again: Mapped[bool | None] = mapped_column()
    free_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AuditEvent(Base):
    """Append-only audit trail of who did what to which row (spec 014).

    Tenant-scoped and staff-only: a client session sees zero rows under the
    RLS policy (the same `firm_id AND staff-only` shape ADR-0007 uses for
    documents/drafts/feedback). `metadata` is a reserved attribute name on a
    SQLAlchemy declarative base (it holds the MetaData), so the Python
    attribute is `payload` mapped to the `metadata` column.
    """

    __tablename__ = "audit_events"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    target_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    payload: Mapped[dict] = mapped_column(
        "metadata", JSONB, default=dict, server_default="{}"
    )
    # Python-side default (not just server_default) so the ORM sets created_at
    # before INSERT and doesn't use INSERT ... RETURNING to fetch it. RETURNING
    # on an RLS table checks the SELECT policy's USING clause on the returned
    # rows, and the staff-only SELECT policy would deny a client's
    # password.change audit insert (spec 011 + 014). server_default stays for
    # raw SQL inserts outside the ORM.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


class Email(Base):
    """Outbound email log (spec 020 / ADR-0009).

    Tenant-scoped via `firm_id`, covered by RLS (ADR-0004). Each row is one
    email attempt: `queued` → `sent` / `failed` / `skipped`. The
    `metadata` column (Python attribute `metadata_` to avoid the SQLAlchemy
    reserved name) carries template-specific data like `deadline_id` and
    `reminder_level` for deduplication (spec 021).
    """

    __tablename__ = "emails"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    to_address: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # HTML alternative body (ADR-0015). When present, the email is sent as
    # multipart/alternative. Nullable — plain-text-only templates leave it NULL.
    html_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    template_key: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="queued", server_default="queued"
    )
    smtp_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSONB, default=dict, server_default="{}"
    )


class FirmSmtpSettings(Base):
    """Per-firm SMTP credentials (ADR-0015).

    Tenant-scoped via `firm_id`, covered by RLS (ADR-0004). The SMTP
    password is encrypted at rest with Fernet (see smtp_encryption_key
    in settings). Falls back to global env-var SMTP config when absent.
    """

    __tablename__ = "firm_smtp_settings"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, unique=True
    )
    smtp_host: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_port: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="587"
    )
    smtp_user: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_password: Mapped[str] = mapped_column(Text, nullable=False)
    smtp_from: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_reply_to: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_use_tls: Mapped[bool] = mapped_column(default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SmsMessage(Base):
    """Outbound SMS log (ADR-0016).

    Tenant-scoped via `firm_id`, covered by RLS (ADR-0004). Each row is
    one SMS attempt: `queued` → `sent` / `failed` / `skipped`. The
    `metadata` column carries template-specific data like `deadline_id`
    and `reminder_level` for deduplication.
    """

    __tablename__ = "sms_messages"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    to_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    template_key: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="queued", server_default="queued"
    )
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSONB, default=dict, server_default="{}"
    )


class EtebsDownload(Base):
    """Per-evrak ETEBS download ledger (ADR-0012 one-download safety).

    Tenant-scoped via `firm_id`, covered by RLS (ADR-0004). One row per
    evrak_no per firm. TÜRKPATENT's DOWNLOAD_DOCUMENT endpoint can be
    called only once per evrak (error 005 on re-download), so Phase 1 of
    the ingest pipeline writes this ledger row (plus the raw PDF bytes in
    object storage) before any parsing — a crash between download and
    processing no longer loses the document to PatentFlow.

    `raw_storage_key`, `raw_response_hash`, and `downloaded_at` are
    nullable because `status='failed'` rows (e.g. 005 with no local blob)
    never got bytes. `source_metadata` carries the full ETEBSNotification
    fields plus part_count/part_descriptions for Phase 2.
    """

    __tablename__ = "etebs_downloads"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    evrak_no: Mapped[str] = mapped_column(Text, nullable=False)
    dosya_no: Mapped[str] = mapped_column(Text, nullable=False)
    raw_storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_response_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    downloaded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # downloaded | processed | failed
    status: Mapped[str] = mapped_column(
        String(20), default="downloaded", server_default="downloaded"
    )
    source_metadata: Mapped[dict] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


class MarksoftMatter(Base):
    """Marksoft matter cache (ADR-0010 / spec 026).

    Tenant-scoped via `firm_id`, covered by RLS (ADR-0004). Populated by
    the Marksoft local connector agent via POST /api/marksoft/sync. The
    ETEBS ingestion task consults this cache when matching DOSYA_NO to
    existing matters, so tebliğ are linked to real matters instead of
    creating stubs.
    """

    __tablename__ = "marksoft_matters"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    application_no: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    applicant: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class FirmSmsSettings(Base):
    """Per-firm SMS gateway credentials (ADR-0016).

    Tenant-scoped via `firm_id`, covered by RLS (ADR-0004). Stores the
    firm's iletiMerkezi API key, hash, and sender ID. Falls back to
    global env-var SMS config when absent.
    """

    __tablename__ = "firm_sms_settings"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, unique=True
    )
    api_key: Mapped[str] = mapped_column(Text, nullable=False)
    api_hash: Mapped[str] = mapped_column(Text, nullable=False)
    sender_id: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DeadlineRuleConfig(Base):
    """Per-firm configurable deadline rules (spec 029).

    Replaces the hardcoded RULES list in app/deadlines.py with DB-backed,
    per-firm rules. Seeded lazily from the defaults on the firm's first
    GET /api/deadline-rules (not on firm creation). The extraction engine
    consults these rules when matching actions to deadlines; if the firm
    has no rows yet, find_rule_for_firm falls back to the hardcoded RULES
    list so extraction still works pre-seed.

    Tenant-scoped via firm_id, covered by RLS (ADR-0004).
    """

    __tablename__ = "deadline_rule_configs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    rule_id: Mapped[str] = mapped_column(String(50), nullable=False)
    action_keyword: Mapped[str] = mapped_column(Text, nullable=False)
    offset_days: Mapped[int] = mapped_column(Integer, nullable=False)
    basis: Mapped[str] = mapped_column(String(30), nullable=False)
    legal_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_tr: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class FeeScheduleEntry(Base):
    """Versioned TÜRKPATENT fee amounts (spec 030).

    Global reference data — NOT tenant-scoped, NOT covered by RLS.
    Every firm sees the same statutory fees. The fee_code is TÜRKPATENT's
    stable code (e.g. "01.01.23" = 3rd-year annuity). A fee_code has at
    most one active entry at any time (effective_to IS NULL or >= today).
    When a new tariff takes effect, the previous entry's effective_to is
    set to the day before the new entry's effective_from.
    """

    __tablename__ = "fee_schedule_entries"

    id: Mapped[uuid.UUID] = _uuid_pk()
    fee_code: Mapped[str] = mapped_column(String(20), nullable=False)
    description_tr: Mapped[str] = mapped_column(Text, nullable=False)
    annuity_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    base_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    vat_amount: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False, default=0, server_default="0"
    )
    statutory_charge: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False, default=0, server_default="0"
    )
    total_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="TRY", server_default="TRY"
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AnnuityPayment(Base):
    """Records an annuity payment for a specific patent (spec 030).

    Tenant-scoped via firm_id, covered by RLS (ADR-0004). One row per
    (file_id, annuity_year). Created on first payment; the annuity list
    endpoint computes unpaid years on the fly from filing_date.
    """

    __tablename__ = "annuity_payments"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    annuity_year: Mapped[int] = mapped_column(Integer, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    paid_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    paid_amount: Mapped[float | None] = mapped_column(Numeric(12, 2))
    is_grace_period: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    status: Mapped[str] = mapped_column(
        String(20), default="unpaid", server_default="unpaid"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class EpatsChecklist(Base):
    """EPATS action checklist for a matter (spec 031).

    Preparation/tracking only — PatentFlow does NOT file in EPATS. The
    operator completes the action in EPATS manually and records
    confirmation here. Tenant-scoped via firm_id, covered by RLS.
    """

    __tablename__ = "epats_checklists"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    action_type: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="preparing", server_default="preparing"
    )
    filed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    filed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    receipt_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id")
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class EpatsChecklistItem(Base):
    """Individual checklist item within an EPATS checklist (spec 031).

    Tenant-scoped via firm_id, covered by RLS. Items are seeded from
    CHECKLIST_TEMPLATES on checklist creation.
    """

    __tablename__ = "epats_checklist_items"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    checklist_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("epats_checklists.id", ondelete="CASCADE"),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(Text, nullable=False)
    is_checked: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class PatentCorpus(Base):
    """Global TR patent corpus for prior-art search (spec 033).

    NOT tenant-scoped — this is a shared index of ~148K TR patents from
    Google BigQuery (ADR-0017), embedded with BGE-M3 (ADR-0018). Written
    only by the corpus sync task; read by the prior-art search task.
    No RLS — all firms query the same corpus.
    """

    __tablename__ = "patent_corpus"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    publication_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    country: Mapped[str] = mapped_column(String(10), nullable=False)
    doc_number: Mapped[str] = mapped_column(String(50), nullable=False)
    kind: Mapped[str | None] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    title_localized: Mapped[str | None] = mapped_column(Text)
    abstract: Mapped[str | None] = mapped_column(Text)
    applicants: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    inventors: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    ipc_classes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    cpc_classes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    filing_date: Mapped[date | None] = mapped_column(Date)
    publication_date: Mapped[date | None] = mapped_column(Date)
    priority_date: Mapped[date | None] = mapped_column(Date)
    family_id: Mapped[str | None] = mapped_column(String(50))
    embedding: Mapped[Any] = mapped_column(Vector(1024), nullable=False)
    embedded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    corpus_synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PriorArtSearch(Base):
    """Prior-art search record (spec 033). Tenant-scoped via firm_id, RLS.

    Created when a user submits an invention disclosure. The background
    task embeds the query, runs pgvector similarity search against
    patent_corpus, stores results in prior_art_results, and generates
    a novelty risk summary via LLM.
    """

    __tablename__ = "prior_art_searches"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    query_embedding: Mapped[Any | None] = mapped_column(Vector(1024), nullable=True)
    extracted_keywords: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    extracted_classes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    result_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    novelty_risk: Mapped[str | None] = mapped_column(String(20))
    risk_summary: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class PriorArtResult(Base):
    """Individual prior-art search result (spec 033). Tenant-scoped, RLS.

    Denormalized bibliographic data from patent_corpus for display without
    a join. Includes similarity score and user relevance assessment.
    """

    __tablename__ = "prior_art_results"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    search_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("prior_art_searches.id", ondelete="CASCADE"),
        nullable=False,
    )
    corpus_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patent_corpus.id"), nullable=False
    )
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    abstract: Mapped[str | None] = mapped_column(Text)
    applicants: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    inventors: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    ipc_classes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    cpc_classes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    filing_date: Mapped[date | None] = mapped_column(Date)
    publication_date: Mapped[date | None] = mapped_column(Date)
    priority_date: Mapped[date | None] = mapped_column(Date)
    family_id: Mapped[str | None] = mapped_column(String(50))
    url: Mapped[str] = mapped_column(Text, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    relevant: Mapped[bool | None] = mapped_column(Boolean)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ClassificationSuggestion(Base):
    """CPC/IPC classification suggestion (spec 034). Tenant-scoped via
    firm_id, RLS. Tracks LLM-suggested classification codes and their
    review status (pending/accepted/rejected)."""

    __tablename__ = "classification_suggestions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    scheme: Mapped[str] = mapped_column(String(10), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    code_title: Mapped[str | None] = mapped_column(Text)
    reasoning: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    model_used: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )


class ClaimComparison(Base):
    """Claim comparison assistant (spec 035). Tenant-scoped via firm_id,
    RLS. Tracks an LLM-based element-by-element comparison of a patent
    claim against a prior-art document."""

    __tablename__ = "claim_comparisons"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    prior_art_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_label: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    model_used: Mapped[str | None] = mapped_column(String(100))
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class ClaimComparisonElement(Base):
    """Individual element in a claim comparison chart (spec 035).
    Tenant-scoped via firm_id, RLS."""

    __tablename__ = "claim_comparison_elements"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    comparison_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("claim_comparisons.id", ondelete="CASCADE"),
        nullable=False,
    )
    element_text: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)
    confidence: Mapped[str] = mapped_column(String(10), nullable=False)
    source_snippet: Mapped[str | None] = mapped_column(Text)
    reasoning: Mapped[str | None] = mapped_column(Text)
    argument_opportunity: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# Every table above except `firms` itself carries `firm_id` and is protected
# by Postgres RLS -- see alembic/versions/0001_initial.py and
# docs/adr/0004-tenant-isolation-row-level-security.md. Adding a new
# tenant-scoped table means adding both the column AND the RLS policy in the
# same migration -- one without the other is exactly the gap ADR-0004 exists
# to close.
TENANT_SCOPED_TABLES = (
    "users",
    "patent_files",
    "documents",
    "deadlines",
    "ai_drafts",
    "user_feedback",
    "audit_events",
    "emails",
    "etebs_downloads",
    "firm_smtp_settings",
    "sms_messages",
    "firm_sms_settings",
    "marksoft_matters",
    "deadline_rule_configs",
    "annuity_payments",
    "epats_checklists",
    "epats_checklist_items",
    "prior_art_searches",
    "prior_art_results",
    "classification_suggestions",
    "claim_comparison_elements",
    "claim_comparisons",
)
