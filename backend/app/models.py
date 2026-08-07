import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Per-firm ETEBS token (spec 025). The operator pastes today's 24h
    # token from the UI. Falls back to settings.etebs_token env var when
    # NULL (pilot compatibility). Never returned to the frontend after set.
    etebs_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    etebs_token_set_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # 'staff' | 'client' -- read from here on every request rather than carried
    # in the JWT, so a downgraded role takes effect immediately (ADR-0007).
    role: Mapped[str] = mapped_column(String(20), default="staff", server_default="staff")
    # Phone number for SMS reminders (ADR-0016). Nullable — not every staff
    # user has one, and SMS is only sent to those who do.
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PatentFile(Base):
    __tablename__ = "patent_files"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)
    application_no: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(50), default="active", server_default="active")
    filing_date: Mapped[date | None] = mapped_column(Date)
    priority_date: Mapped[date | None] = mapped_column(Date)
    applicant: Mapped[str | None] = mapped_column(Text)
    inventor: Mapped[str | None] = mapped_column(Text)
    # IP matter type (ADR-0008): patent | trademark | design | utility_model.
    # Nullable — existing rows and CSV imports without a type column stay NULL.
    # No CHECK constraint: TÜRKPATENT's IP type set is open.
    ip_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    # The applicant's portal login, if they have one. NULL = no client can see
    # this file, which is the default and the safe direction (ADR-0007).
    client_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)
    file_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("patent_files.id", ondelete="CASCADE"), nullable=False)
    document_type: Mapped[str] = mapped_column(String(50), nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    upload_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    processed_status: Mapped[str] = mapped_column(String(50), default="pending", server_default="pending")
    processing_error: Mapped[str | None] = mapped_column(Text)
    ocr_text: Mapped[str | None] = mapped_column(Text)
    extracted_data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    extracted_data_version: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")


class Deadline(Base):
    __tablename__ = "deadlines"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)
    file_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("patent_files.id", ondelete="CASCADE"), nullable=False)
    deadline_type: Mapped[str] = mapped_column(String(50), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(50), default="pending", server_default="pending")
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
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)
    file_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("patent_files.id", ondelete="CASCADE"), nullable=False)
    template_name: Mapped[str] = mapped_column(String(50), nullable=False)
    input_params: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    output_text: Mapped[str | None] = mapped_column(Text)
    model_used: Mapped[str | None] = mapped_column(String(100))
    token_usage: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(50), default="pending", server_default="pending")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Deliberately no `user_feedback` column here -- see docs/specs/005-ai-drafts.md.
    # Feedback lives only in UserFeedback; a duplicate column here would drift
    # out of sync with it.


class UserFeedback(Base):
    __tablename__ = "user_feedback"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    file_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("patent_files.id", ondelete="CASCADE"))
    draft_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_drafts.id", ondelete="CASCADE"))
    rating: Mapped[int | None] = mapped_column(Integer)
    time_saved_minutes: Mapped[int | None] = mapped_column(Integer)
    would_use_again: Mapped[bool | None] = mapped_column()
    free_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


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
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    target_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    payload: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, server_default="{}")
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
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)
    to_address: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # HTML alternative body (ADR-0015). When present, the email is sent as
    # multipart/alternative. Nullable — plain-text-only templates leave it NULL.
    html_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    template_key: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", server_default="queued")
    smtp_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, server_default="{}")


class FirmSmtpSettings(Base):
    """Per-firm SMTP credentials (ADR-0015).

    Tenant-scoped via `firm_id`, covered by RLS (ADR-0004). The SMTP
    password is encrypted at rest with Fernet (see smtp_encryption_key
    in settings). Falls back to global env-var SMTP config when absent.
    """

    __tablename__ = "firm_smtp_settings"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, unique=True)
    smtp_host: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_port: Mapped[int] = mapped_column(Integer, nullable=False, server_default="587")
    smtp_user: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_password: Mapped[str] = mapped_column(Text, nullable=False)
    smtp_from: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_reply_to: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_use_tls: Mapped[bool] = mapped_column(default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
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
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)
    to_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    template_key: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", server_default="queued")
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, server_default="{}")


class FirmSmsSettings(Base):
    """Per-firm SMS gateway credentials (ADR-0016).

    Tenant-scoped via `firm_id`, covered by RLS (ADR-0004). Stores the
    firm's iletiMerkezi API key, hash, and sender ID. Falls back to
    global env-var SMS config when absent.
    """

    __tablename__ = "firm_sms_settings"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, unique=True)
    api_key: Mapped[str] = mapped_column(Text, nullable=False)
    api_hash: Mapped[str] = mapped_column(Text, nullable=False)
    sender_id: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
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
    "firm_smtp_settings",
    "sms_messages",
    "firm_sms_settings",
)
