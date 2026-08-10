import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def _validate_password_complexity(v: str) -> str:
    """Enforce minimum password strength (SYS-AUTH-001).

    Min 8 chars, at least one letter and one digit. Max 128 to
    prevent DoS via expensive bcrypt hashing.
    """
    if len(v) < 8:
        raise ValueError("Şifre en az 8 karakter olmalıdır.")
    if len(v) > 128:
        raise ValueError("Şifre 128 karakterden uzun olamaz.")
    if not any(c.isalpha() for c in v):
        raise ValueError("Şifre en az bir harf içermelidir.")
    if not any(c.isdigit() for c in v):
        raise ValueError("Şifre en az bir rakam içermelidir.")
    return v


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    firm_name: str = Field(..., min_length=1, max_length=255)

    @field_validator("password")
    @classmethod
    def _validate_password(cls, v: str) -> str:
        return _validate_password_complexity(v)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _validate_new_password(cls, v: str) -> str:
        return _validate_password_complexity(v)


class TokenResponse(BaseModel):
    access_token: str


class MeResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    firm_id: uuid.UUID
    firm_name: str
    role: str


class ClientCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str | None = None


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str


class AssignClientRequest(BaseModel):
    client_user_id: uuid.UUID | None


class PatentFileCreate(BaseModel):
    application_no: str
    title: str | None = None
    filing_date: date | None = None
    priority_date: date | None = None
    applicant: str | None = None
    inventor: str | None = None
    ip_type: str | None = None


class PatentFileUpdate(BaseModel):
    title: str | None = None
    status: str | None = None
    filing_date: date | None = None
    applicant: str | None = None
    inventor: str | None = None
    ip_type: str | None = None


class PatentFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_no: str
    title: str | None
    status: str
    filing_date: date | None
    applicant: str | None
    inventor: str | None
    ip_type: str | None
    # Which client login (if any) can see this file in the portal (spec 010).
    client_user_id: uuid.UUID | None = None
    created_at: datetime


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_type: str
    original_filename: str | None
    processed_status: str
    processing_error: str | None
    ocr_text: str | None
    extracted_data: dict
    upload_date: datetime


class DeadlineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    deadline_type: str
    due_date: date
    description: str | None
    status: str
    rule_id: str | None = None
    basis_date: date | None = None
    offset_days: int | None = None
    confidence: str | None = None


# The allowed deadline statuses (spec 013 + spec 023's needs_review). A
# Literal, not a hand-rolled check, so Pydantic returns the standard 422
# rather than a route-level raise — consistent with every other validated
# field in the app.
DeadlineStatus = Literal["pending", "needs_review", "completed", "cancelled"]


class DeadlineCreate(BaseModel):
    deadline_type: str
    due_date: date
    description: str | None = None
    status: DeadlineStatus = "pending"


class DeadlineUpdate(BaseModel):
    deadline_type: str | None = None
    due_date: date | None = None
    description: str | None = None
    status: DeadlineStatus | None = None
    # Required when overriding a rule-derived due_date (spec 023 / ADR-005
    # point 4). Ignored for manual deadlines (rule_id = NULL).
    reason: str | None = None


class DeadlineWithFileOut(BaseModel):
    """A deadline plus enough of its file to render a cross-file list row
    without a second request per deadline (spec 009)."""

    id: uuid.UUID
    file_id: uuid.UUID
    deadline_type: str
    due_date: date
    description: str | None
    status: str
    application_no: str
    file_title: str | None


class DeadlineReviewOut(DeadlineWithFileOut):
    """A needs_review deadline with explainability fields (spec 023).
    Extends DeadlineWithFileOut so the review queue row renders the same
    file context as a normal list row, plus the rule/basis/offset/confidence
    that explains why the engine suggested this deadline."""

    rule_id: str | None
    basis_date: date | None
    offset_days: int | None
    confidence: str | None
    rule_description_tr: str | None


class DeadlineApprove(BaseModel):
    """Approve a reviewed deadline, optionally overriding the suggested date
    (spec 023). If due_date is provided and differs, the current due_date is
    saved to previous_due_date before the update."""

    due_date: date | None = None


class PortalFileOut(BaseModel):
    """What a client may see about their own file.

    Deliberately omits applicant, inventor, documents and drafts: the schema
    is the second line of defence behind RLS, so a policy mistake still can't
    serialise an official letter or an unreviewed draft into a client
    response (spec 010).
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_no: str
    title: str | None
    status: str
    filing_date: date | None
    deadlines: list[DeadlineOut]


class PatentFileDetailOut(PatentFileOut):
    documents: list[DocumentOut]
    deadlines: list[DeadlineOut]


class DraftCreate(BaseModel):
    template_name: str
    params: dict = {}


class DraftUpdate(BaseModel):
    """Edit/approve/reject a draft (spec 016). `output_text` alone saves an
    in-progress edit (status stays ready); `status` approves or rejects. Both
    can be sent together -- approving with an edited text stores the edited
    version atomically."""

    output_text: str | None = None
    status: Literal["approved", "rejected"] | None = None


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    template_name: str
    output_text: str | None
    status: str
    created_at: datetime


class AuditEventOut(BaseModel):
    """One audit trail row. `actor_email` is joined from `users` (NULL for
    system actions like extraction); `metadata` mirrors the `audit_events.
    metadata` JSONB column (the model attribute is `payload` because
    `metadata` is reserved on a SQLAlchemy declarative base)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_email: str | None
    action: str
    target_type: str
    target_id: uuid.UUID | None
    metadata: dict
    created_at: datetime


class ImportRowResult(BaseModel):
    row_number: int
    application_no: str | None
    title: str | None
    filing_date: date | None
    applicant: str | None
    inventor: str | None
    ip_type: str | None
    valid: bool
    errors: list[str]


class ImportPreview(BaseModel):
    total_rows: int
    valid_rows: int
    invalid_rows: int
    duplicates: int
    rows: list[ImportRowResult]
    session_token: str
    error: str | None = None


class ImportResult(BaseModel):
    created: int
    file_ids: list[uuid.UUID]


class ReportSummary(BaseModel):
    """Firm-wide operational metrics (spec 018). Every figure is computed
    from RLS-scoped queries — no firm_id filter, RLS supplies it."""

    matters_by_status: dict[str, int]
    overdue_deadlines: int
    deadlines_due_within_30_days: int
    ai_drafts_by_state: dict[str, int]
    ai_drafts_accepted_share: float


class DeadlineUrgencyOut(BaseModel):
    """Urgency counts for nav badge and dashboard alert (spec 022).

    Each count is independent (not cumulative): `due_within_7_days` excludes
    today and overdue; `due_within_30_days` excludes the 7-day window. The
    frontend sums the ones it wants for badge display.
    """

    overdue: int
    due_today: int
    due_within_7_days: int
    due_within_30_days: int


# --- Fee/renewal tracking (spec 030) ---


class AnnuityOut(BaseModel):
    """A computed or paid annuity for a patent (spec 030)."""

    model_config = ConfigDict(from_attributes=True)

    file_id: uuid.UUID
    application_no: str
    file_title: str | None
    filing_date: date
    annuity_year: int
    due_date: date
    grace_deadline: date
    fee_total: float | None
    is_overdue: bool
    is_in_grace: bool
    status: str  # unpaid | paid | lapsed
    paid_date: date | None = None
    paid_amount: float | None = None


class AnnuityPay(BaseModel):
    """Request body for recording an annuity payment."""

    paid_date: date
    paid_amount: float
    is_grace_period: bool = False


class AnnuityPaymentOut(BaseModel):
    """A stored annuity payment record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_id: uuid.UUID
    annuity_year: int
    due_date: date
    paid_date: date | None
    paid_amount: float | None
    is_grace_period: bool
    status: str


class FeeScheduleEntryOut(BaseModel):
    """An active or historical fee schedule entry (spec 030)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    fee_code: str
    description_tr: str
    annuity_year: int | None
    base_amount: float
    vat_amount: float
    statutory_charge: float
    total_amount: float
    currency: str
    effective_from: date
    effective_to: date | None
    source_description: str | None


class FeeScheduleEntryCreate(BaseModel):
    """Request body for adding a new fee schedule entry."""

    fee_code: str
    description_tr: str
    annuity_year: int | None = None
    base_amount: float
    vat_amount: float = 0
    statutory_charge: float = 0
    total_amount: float
    effective_from: date
    source_description: str | None = None


# --- EPATS workflow helper (spec 031) ---


class ChecklistItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    is_checked: bool
    checked_at: datetime | None = None
    sort_order: int


class ChecklistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_id: uuid.UUID
    action_type: str
    title: str
    status: str
    filed_date: date | None = None
    filed_by: uuid.UUID | None = None
    receipt_document_id: uuid.UUID | None = None
    notes: str | None = None
    items: list[ChecklistItemOut] = []


class ChecklistCreate(BaseModel):
    file_id: uuid.UUID
    action_type: str
    title: str
    notes: str | None = None


class ChecklistItemToggle(BaseModel):
    is_checked: bool


class ChecklistFile(BaseModel):
    filed_date: date
    receipt_document_id: uuid.UUID | None = None
    notes: str | None = None


# --- Portfolio analytics (spec 032) ---


class DeadlineRiskDistribution(BaseModel):
    overdue: int
    due_within_7_days: int
    due_within_30_days: int
    in_grace_period: int
    completed_this_month: int
    cancelled: int


class AnnuityExposure(BaseModel):
    next_year_total: float
    next_year_count: int
    year_after_total: float
    year_after_count: int
    three_year_total: float
    three_year_count: int
    at_risk_count: int
    at_risk_total: float


class PortfolioAnalytics(BaseModel):
    matters_by_ip_type: dict[str, int]
    matters_by_status: dict[str, int]
    filings_by_year: dict[str, int]
    deadline_risk: DeadlineRiskDistribution
    annuity_exposure: AnnuityExposure


# --- Prior-art search (spec 033) ---


class PriorArtSearchCreate(BaseModel):
    query_text: str
    file_id: uuid.UUID | None = None


class PriorArtResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    similarity_score: float
    title: str
    abstract: str | None = None
    applicants: list[str] = []
    inventors: list[str] = []
    ipc_classes: list[str] = []
    cpc_classes: list[str] = []
    filing_date: date | None = None
    publication_date: date | None = None
    priority_date: date | None = None
    family_id: str | None = None
    url: str
    rank: int
    reviewed: bool
    relevant: bool | None = None
    notes: str | None = None


class PriorArtSearchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_id: uuid.UUID | None = None
    query_text: str
    extracted_keywords: list[str] = []
    extracted_classes: list[str] = []
    status: str
    result_count: int
    novelty_risk: str | None = None
    risk_summary: str | None = None
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None
    results: list[PriorArtResultOut] = []


class PriorArtSearchSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_id: uuid.UUID | None = None
    query_text: str
    status: str
    result_count: int
    novelty_risk: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class PriorArtResultUpdate(BaseModel):
    relevant: bool | None = None
    notes: str | None = None


class CorpusStatsOut(BaseModel):
    total_patents: int
    embedded_count: int
    last_sync_at: datetime | None = None


# --- Classification suggestion (spec 034) ---


class ClassificationSuggestRequest(BaseModel):
    scheme: Literal["both", "ipc", "cpc"] = "both"
    text_source: Literal["file", "document", "override"] = "file"
    text_override: str | None = None
    keep_rejected: bool = True


class ClassificationSuggestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scheme: str
    code: str
    code_title: str | None = None
    reasoning: str | None = None
    confidence: str
    status: str
    model_used: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: uuid.UUID | None = None


class ClassificationSuggestionReview(BaseModel):
    status: Literal["accepted", "rejected"]


class FileClassificationOut(BaseModel):
    ipc_classes: list[str]
    cpc_classes: list[str]


class ClassificationSuggestResponse(BaseModel):
    task_id: str


# --- Claim comparison (spec 035) ---


class ClaimComparisonCreate(BaseModel):
    claim_text: str
    claim_label: str | None = None
    prior_art_document_id: uuid.UUID


class ClaimComparisonElementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    element_text: str
    sort_order: int
    verdict: str
    confidence: str
    source_snippet: str | None = None
    reasoning: str | None = None
    argument_opportunity: str | None = None
    notes: str | None = None


class ClaimComparisonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_id: uuid.UUID
    claim_text: str
    claim_label: str | None = None
    prior_art_document_id: uuid.UUID
    status: str
    error_message: str | None = None
    model_used: str | None = None
    created_by: uuid.UUID
    created_at: datetime
    completed_at: datetime | None = None
    elements: list[ClaimComparisonElementOut] = []


class ClaimComparisonSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_label: str | None = None
    status: str
    created_at: datetime
    completed_at: datetime | None = None
    element_count: int = 0


class ClaimComparisonElementNotesUpdate(BaseModel):
    notes: str | None = None
