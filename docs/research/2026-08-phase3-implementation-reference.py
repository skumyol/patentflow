"""
Phase 3 implementation reference — deadline rule engine, fee calculator,
and integration adapters.

This is a RESEARCH REFERENCE, not production code. It accompanies
docs/research/2026-08-turkish-patent-operations-research.md and shows the
shapes the implementation should take. All deadline rules require
qualified Turkish IP review before production encoding.

Python 3.12, Pydantic, httpx. No EPATS filing automation — no public
filing contract has been verified (see research note §3.2).
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum
from typing import Any, Protocol

import httpx
from dateutil.relativedelta import relativedelta
from pydantic import BaseModel


# ---------------------------------------------------------------------------
# 1. Store source events separately from calculated deadlines
# ---------------------------------------------------------------------------

# SQL schema (see research note §7.A–C):
#
# CREATE TYPE deadline_status AS ENUM (
#     'suggested', 'approved', 'superseded', 'cancelled'
# );
#
# CREATE TABLE legal_events (
#     id UUID PRIMARY KEY,
#     matter_id UUID NOT NULL,
#     event_type TEXT NOT NULL,
#     event_date DATE,
#     occurred_at TIMESTAMPTZ,
#     source_system TEXT NOT NULL,
#     source_record_id TEXT,
#     source_document_id UUID,
#     source_payload_hash TEXT NOT NULL,
#     imported_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
#     imported_by TEXT NOT NULL,
#     raw_payload JSONB NOT NULL,
#     UNIQUE (source_system, source_record_id, source_payload_hash)
# );
#
# CREATE TABLE rule_versions (
#     id UUID PRIMARY KEY,
#     rule_code TEXT NOT NULL,
#     jurisdiction TEXT NOT NULL,
#     legal_regime TEXT NOT NULL,
#     effective_from DATE NOT NULL,
#     effective_to DATE,
#     trigger_event_type TEXT NOT NULL,
#     calculation_config JSONB NOT NULL,
#     authority TEXT NOT NULL,
#     legal_reference TEXT NOT NULL,
#     source_url TEXT,
#     source_snapshot_hash TEXT,
#     reviewed_by TEXT,
#     reviewed_at TIMESTAMPTZ,
#     UNIQUE (rule_code, legal_regime, effective_from)
# );
#
# CREATE TABLE deadline_candidates (
#     id UUID PRIMARY KEY,
#     matter_id UUID NOT NULL,
#     source_event_id UUID NOT NULL REFERENCES legal_events(id),
#     rule_version_id UUID NOT NULL REFERENCES rule_versions(id),
#     deadline_type TEXT NOT NULL,
#     deadline_date DATE NOT NULL,
#     status deadline_status NOT NULL DEFAULT 'suggested',
#     calculation_trace JSONB NOT NULL,
#     confidence NUMERIC(4, 3) NOT NULL,
#     approved_by TEXT,
#     approved_at TIMESTAMPTZ,
#     created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
# );
#
# This prevents an imported ETEBS date or LLM-extracted date from
# immediately becoming an authoritative docket deadline.


# ---------------------------------------------------------------------------
# 2. Typed deadline calculations
# ---------------------------------------------------------------------------


class RuleError(ValueError):
    """Raised when the evidence required by a legal rule is missing."""


class RecoveryTrigger(StrEnum):
    """The controlling trigger must remain configurable until Turkish
    counsel resolves the notification/publication discrepancy (§1.4.5)."""
    TERMINATION_NOTIFICATION = "termination_notification"
    LAPSE_PUBLICATION = "lapse_publication"


@dataclass(frozen=True)
class DeadlineResult:
    rule_code: str
    deadline: date
    trace: dict[str, Any]
    requires_human_review: bool = True


def add_calendar_months(value: date, months: int) -> date:
    """Add calendar months rather than a fixed number of days.

    31 January + 1 month becomes the last valid date in February.
    Do not apply a working-day adjustment unless a reviewed rule
    explicitly requires one.
    """
    return value + relativedelta(months=months)


def calculate_search_request(filing_date: date) -> DeadlineResult:
    return DeadlineResult(
        rule_code="TR_PATENT_SEARCH_REQUEST",
        deadline=add_calendar_months(filing_date, 12),
        trace={
            "trigger": "filing_date",
            "trigger_date": filing_date.isoformat(),
            "operation": "add_calendar_months",
            "months": 12,
        },
    )


def calculate_examination_request(
    search_report_notification_date: date,
) -> DeadlineResult:
    return DeadlineResult(
        rule_code="TR_EXAMINATION_REQUEST",
        deadline=add_calendar_months(search_report_notification_date, 3),
        trace={
            "trigger": "search_report_notification_date",
            "trigger_date": search_report_notification_date.isoformat(),
            "months": 3,
        },
    )


def calculate_further_processing(
    consequence_notification_date: date,
) -> DeadlineResult:
    """The trigger is the notification of the legal consequence—not
    simply the original missed deadline (Art. 107, §1.6 correction)."""
    return DeadlineResult(
        rule_code="TR_FURTHER_PROCESSING",
        deadline=add_calendar_months(consequence_notification_date, 2),
        trace={
            "trigger": "consequence_notification_date",
            "trigger_date": consequence_notification_date.isoformat(),
            "months": 2,
        },
    )


# --- EP validation's conditional additional period (§1.4.1) -------------


@dataclass(frozen=True)
class EPValidationDeadlines:
    ordinary_translation_due: date
    extended_translation_due: date | None
    extension_eligible: bool
    trace: dict[str, Any]


def calculate_ep_validation(
    grant_mention_publication_date: date,
    publication_fee_paid_at: date | None,
    surcharge_paid_at: date | None,
) -> EPValidationDeadlines:
    ordinary_due = add_calendar_months(
        grant_mention_publication_date,
        3,
    )

    extension_eligible = (
        publication_fee_paid_at is not None
        and surcharge_paid_at is not None
        and publication_fee_paid_at <= ordinary_due
        and surcharge_paid_at <= ordinary_due
    )

    return EPValidationDeadlines(
        ordinary_translation_due=ordinary_due,
        extended_translation_due=(
            add_calendar_months(ordinary_due, 3)
            if extension_eligible
            else None
        ),
        extension_eligible=extension_eligible,
        trace={
            "trigger": "grant_mention_publication_date",
            "trigger_date": grant_mention_publication_date.isoformat(),
            "ordinary_period_months": 3,
            "publication_fee_paid_at": (
                publication_fee_paid_at.isoformat()
                if publication_fee_paid_at
                else None
            ),
            "surcharge_paid_at": (
                surcharge_paid_at.isoformat()
                if surcharge_paid_at
                else None
            ),
            "extension_condition": (
                "Both fee and surcharge paid by ordinary deadline"
            ),
        },
    )


# --- Do not silently choose the annual-fee recovery trigger (§1.4.5) ----


def calculate_annuity_recovery(
    *,
    trigger_policy: RecoveryTrigger,
    termination_notification_date: date | None,
    lapse_publication_date: date | None,
) -> DeadlineResult:
    """The controlling trigger must remain configurable until Turkish
    counsel resolves the notification/publication discrepancy."""
    if trigger_policy == RecoveryTrigger.TERMINATION_NOTIFICATION:
        if termination_notification_date is None:
            raise RuleError(
                "Termination notification date is required."
            )
        trigger_date = termination_notification_date

    elif trigger_policy == RecoveryTrigger.LAPSE_PUBLICATION:
        if lapse_publication_date is None:
            raise RuleError("Lapse publication date is required.")
        trigger_date = lapse_publication_date

    else:
        raise RuleError(f"Unsupported trigger policy: {trigger_policy}")

    return DeadlineResult(
        rule_code="TR_ANNUITY_RECOVERY",
        deadline=add_calendar_months(trigger_date, 2),
        trace={
            "trigger_policy": trigger_policy.value,
            "trigger_date": trigger_date.isoformat(),
            "months": 2,
            "legal_validation_required": True,
        },
        requires_human_review=True,
    )


# ---------------------------------------------------------------------------
# 3. Versioned fee calculation (use Decimal, never float)
# ---------------------------------------------------------------------------


MONEY = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class PublishedFee:
    fee_code: str
    total: Decimal
    statutory_charge: Decimal
    currency: str
    effective_from: date
    effective_to: date | None = None


def calculate_late_annuity(
    fee: PublishedFee,
    surcharge_rate: Decimal = Decimal("0.25"),
) -> Decimal:
    """Apply the surcharge only to the component excluding the statutory
    charge (§6 second-pass finding).

    Formula: total + rate × (total − statutory_charge)

    The formula remains version-controlled because the authority may
    amend it.
    """
    surcharge_base = fee.total - fee.statutory_charge

    if surcharge_base < 0:
        raise ValueError(
            "Statutory charge cannot exceed the published total."
        )

    return money(
        fee.total + surcharge_base * surcharge_rate
    )


def calculate_recovery_fee(
    payable_fee: Decimal,
    multiplier: Decimal = Decimal("1.50"),
) -> Decimal:
    return money(payable_fee * multiplier)


# Test:
#   fee = PublishedFee("01.01.23", Decimal("1000.00"),
#                      Decimal("100.00"), "TRY", date(2026, 1, 1))
#   calculate_late_annuity(fee)  # → 1225.00  (1000 + 25% × 900)


def select_active_fee(
    schedules: list[PublishedFee],
    fee_code: str,
    legally_relevant_date: date,
) -> PublishedFee:
    """Resolve the active fee version. Do not assume every schedule
    changes only on 1 January — mid-year amendments are possible (§6)."""
    matches = [
        schedule
        for schedule in schedules
        if schedule.fee_code == fee_code
        and schedule.effective_from <= legally_relevant_date
        and (
            schedule.effective_to is None
            or legally_relevant_date <= schedule.effective_to
        )
    ]

    if len(matches) != 1:
        raise LookupError(
            f"Expected one active schedule for {fee_code} on "
            f"{legally_relevant_date}; found {len(matches)}."
        )

    return matches[0]


# ---------------------------------------------------------------------------
# 4. Import fee tables from an approved snapshot
# ---------------------------------------------------------------------------

# Given TÜRKPATENT's portal-use constraints (§3.2), initially import a
# reviewed CSV or saved HTML snapshot rather than run an uncontrolled
# scraper.

REQUIRED_COLUMNS = {
    "fee_code",
    "description_tr",
    "total",
    "statutory_charge",
    "currency",
    "effective_from",
}


def sha256_file(path) -> str:
    import pathlib
    path = pathlib.Path(path)
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_decimal(raw: str) -> Decimal:
    """Supports 1.234,56 / 1234,56 / 1234.56.

    Confirm source formatting before production deployment.
    """
    value = raw.strip().replace("₺", "").replace("TRY", "").strip()

    if "," in value and "." in value:
        value = value.replace(".", "").replace(",", ".")
    elif "," in value:
        value = value.replace(",", ".")

    return Decimal(value)


def import_fee_snapshot(path) -> tuple[str, list[dict]]:
    import pathlib
    path = pathlib.Path(path)
    snapshot_hash = sha256_file(path)

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
        if missing:
            raise ValueError(
                f"Fee snapshot is missing columns: {sorted(missing)}"
            )

        records: list[dict] = []
        for row_number, row in enumerate(reader, start=2):
            try:
                records.append(
                    {
                        "fee_code": row["fee_code"].strip(),
                        "description_tr": row["description_tr"].strip(),
                        "total": parse_decimal(row["total"]),
                        "statutory_charge": parse_decimal(
                            row["statutory_charge"]
                        ),
                        "currency": row["currency"].strip(),
                        "effective_from": date.fromisoformat(
                            row["effective_from"].strip()
                        ),
                        "source_snapshot_hash": snapshot_hash,
                        "review_status": "pending",
                    }
                )
            except Exception as exc:
                raise ValueError(
                    f"Invalid row {row_number}: {exc}"
                ) from exc

    return snapshot_hash, records


# Activation should require a separate approval operation:
#
# def approve_fee_schedule(schedule_id, reviewer_user_id):
#     """Implement as a transaction that:
#     1. verifies no overlapping active version;
#     2. closes the prior effective period;
#     3. activates the reviewed version;
#     4. records the reviewer and timestamp;
#     5. writes an immutable audit event.
#     """


# ---------------------------------------------------------------------------
# 5. Marksoft patent API client (public research/detail only, §4.2–4.4)
# ---------------------------------------------------------------------------

MARKSOFT_API_URL = "https://api.marksoft.com.tr/v1/research.php"


class MarksoftError(RuntimeError):
    pass


class PatentSearchQuery(BaseModel):
    bulusbasligi: str | None = None
    haksahibi: str | None = None
    tasnifsinifi: list[str] | None = None


class MarksoftClient:
    def __init__(
        self,
        api_key: str,
        *,
        timeout_seconds: float = 20.0,
    ) -> None:
        if not api_key:
            raise ValueError("Marksoft API key is required.")

        self._api_key = api_key
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            headers={
                "Accept": "application/json",
                "User-Agent": "PatentFlow/1.0",
            },
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self._client.post(
                MARKSOFT_API_URL,
                json=payload,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            # Do not log payload: it contains the API key.
            raise MarksoftError("Marksoft request failed.") from exc

        try:
            result = response.json()
        except ValueError as exc:
            raise MarksoftError("Marksoft returned invalid JSON.") from exc

        if not isinstance(result, dict):
            raise MarksoftError("Unexpected Marksoft response structure.")

        return result

    async def search_patents(
        self,
        query: PatentSearchQuery,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> dict[str, Any]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")

        return await self._post(
            {
                "apikey": self._api_key,
                "type": "patent-search",
                "query": query.model_dump(exclude_none=True),
                "columns": [
                    "basvuruno",
                    "basvurutarihi",
                    "tescilno",
                    "tesciltarihi",
                    "bulusbasligi",
                    "basvurusekli",
                    "korumatipi",
                    "haksahibi",
                    "tasnifsinifi",
                    "patentdurumu",
                ],
                "limit": limit,
                "next": offset,
                "order": "basvurutarihi",
                "desc": True,
            }
        )

    async def get_patent_detail(
        self,
        application_number: str,
    ) -> dict[str, Any]:
        application_number = application_number.strip()
        if not application_number:
            raise ValueError("Application number is required.")

        return await self._post(
            {
                "apikey": self._api_key,
                "type": "patent-detail",
                "query": {"basvuruno": application_number},
            }
        )


# Do not automatically overwrite internal matter fields with Marksoft
# results. Create a reconciliation proposal:
#
# @dataclass(frozen=True)
# class ProposedFieldChange:
#     field: str
#     current_value: str | None
#     external_value: str | None
#     source_system: str
#     requires_review: bool = True


# ---------------------------------------------------------------------------
# 6. ETEBS connector: do not invent the request schema (§3.3)
# ---------------------------------------------------------------------------

ETEBS_DAILY_NOTIFICATIONS_URL = (
    "https://epats.turkpatent.gov.tr/service/"
    "TP/DAILY_NOTIFICATIONS?apikey=etebs"
)


class ETEBSError(RuntimeError):
    pass


class ETEBSTokenProvider(Protocol):
    async def get_valid_token(self) -> str:
        """Return a token from the approved secure credential workflow.

        Do not automate e-Devlet login unless TÜRKPATENT explicitly
        supports that flow.
        """
        ...


class ETEBSPayloadAdapter(Protocol):
    def daily_notifications_payload(
        self,
        token: str,
    ) -> dict[str, Any]:
        """Build the exact body defined by the current official spec."""
        ...


class ETEBSClient:
    def __init__(
        self,
        token_provider: ETEBSTokenProvider,
        payload_adapter: ETEBSPayloadAdapter,
    ) -> None:
        self._token_provider = token_provider
        self._payload_adapter = payload_adapter
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(30.0))

    async def close(self) -> None:
        await self._client.aclose()

    async def get_daily_notifications(self) -> dict[str, Any]:
        token = await self._token_provider.get_valid_token()
        payload = self._payload_adapter.daily_notifications_payload(token)

        try:
            response = await self._client.post(
                ETEBS_DAILY_NOTIFICATIONS_URL,
                json=payload,
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
            result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ETEBSError("ETEBS notification retrieval failed.") from exc

        if not isinstance(result, dict):
            raise ETEBSError("Unexpected ETEBS response structure.")

        return result


class ConfirmedETEBSAdapter:
    """Implement only from the latest official document (§3.3).

    Guessing Turkish field names from an old screenshot would create
    false confidence.
    """

    def daily_notifications_payload(
        self,
        token: str,
    ) -> dict[str, object]:
        raise NotImplementedError(
            "Implement after confirming the current official "
            "ETEBS request schema."
        )


# ---------------------------------------------------------------------------
# 7. Deduplicate external notifications safely
# ---------------------------------------------------------------------------


def canonical_payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


# Use both the external ID and content hash because an authority may
# reuse an identifier while updating content.
#
# async def ingest_external_event(*, source_system, source_record_id,
#                                  payload):
#     payload_hash = canonical_payload_hash(payload)
#     existing_id = await find_event_by_external_identity(
#         source_system=source_system,
#         source_record_id=source_record_id,
#         payload_hash=payload_hash,
#     )
#     if existing_id:
#         return existing_id
#     return await insert_legal_event(
#         source_system=source_system,
#         source_record_id=source_record_id,
#         source_payload_hash=payload_hash,
#         raw_payload=payload,
#     )


# ---------------------------------------------------------------------------
# 8. Safer OpenRouter gateway (§2.3, §4.6)
# ---------------------------------------------------------------------------

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


class DocumentClass(StrEnum):
    PUBLIC = "public"
    REDACTED_CONFIDENTIAL = "redacted_confidential"
    CONFIDENTIAL = "confidential"
    SPECIAL_CATEGORY = "special_category"


class AIComplianceError(PermissionError):
    pass


class ExternalAIGateway:
    def __init__(
        self,
        *,
        api_key: str,
        approved_model: str,
        approved_provider: str,
    ) -> None:
        self._api_key = api_key
        self._approved_model = approved_model
        self._approved_provider = approved_provider
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(60.0))

    async def close(self) -> None:
        await self._client.aclose()

    @staticmethod
    def assert_processing_allowed(classification: DocumentClass) -> None:
        allowed = {
            DocumentClass.PUBLIC,
            DocumentClass.REDACTED_CONFIDENTIAL,
        }
        if classification not in allowed:
            raise AIComplianceError(
                f"External AI is blocked for {classification.value} "
                "documents."
            )

    async def complete(
        self,
        *,
        messages: list[dict[str, str]],
        classification: DocumentClass,
    ) -> dict[str, Any]:
        self.assert_processing_allowed(classification)

        body = {
            "model": self._approved_model,
            "messages": messages,
            "provider": {
                "only": [self._approved_provider],
                "allow_fallbacks": False,
                "data_collection": "deny",
                "zdr": True,
            },
            "temperature": 0,
        }

        try:
            response = await self._client.post(
                OPENROUTER_CHAT_URL,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
            response.raise_for_status()
            result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError("External AI request failed.") from exc

        if not isinstance(result, dict):
            raise RuntimeError("Unexpected external AI response.")

        # Store only operational metadata—not messages or completions.
        # await record_ai_audit_event(
        #     request_id=result.get("id"),
        #     requested_model=self._approved_model,
        #     returned_model=result.get("model"),
        #     provider_policy={...},
        #     document_class=classification.value,
        # )

        return result


# ZDR limits routing to endpoints represented as zero-retention, but
# OpenRouter notes in-memory prompt caching may still be considered
# compatible with its ZDR policy. ZDR is NOT a substitute for the
# required contractual and KVKK analysis.


# --- Second independent server-side policy (do not trust request code) --


@dataclass(frozen=True)
class FirmAIPolicy:
    external_ai_enabled: bool
    maximum_document_class: DocumentClass
    approved_models: frozenset[str]
    approved_providers: frozenset[str]


def enforce_firm_policy(
    policy: FirmAIPolicy,
    *,
    model: str,
    provider: str,
    classification: DocumentClass,
) -> None:
    if not policy.external_ai_enabled:
        raise AIComplianceError("External AI is disabled for this firm.")

    if model not in policy.approved_models:
        raise AIComplianceError("Model is not approved.")

    if provider not in policy.approved_providers:
        raise AIComplianceError("Provider is not approved.")

    if classification in {
        DocumentClass.CONFIDENTIAL,
        DocumentClass.SPECIAL_CATEGORY,
    }:
        raise AIComplianceError(
            "Document classification exceeds the external-AI policy."
        )


# ---------------------------------------------------------------------------
# 9. Human approval before docket activation
# ---------------------------------------------------------------------------

# async def approve_deadline_candidate(*, candidate_id, reviewer_user_id):
#     async with database.transaction():
#         candidate = await lock_deadline_candidate(candidate_id)
#         if candidate.status != "suggested":
#             raise ValueError(f"Candidate is already {candidate.status}.")
#         if not await reviewer_can_approve(
#             reviewer_user_id, matter_id=candidate.matter_id
#         ):
#             raise PermissionError("Reviewer cannot approve this matter.")
#         await update_candidate_status(
#             candidate_id=candidate_id,
#             status="approved",
#             approved_by=reviewer_user_id,
#         )
#         await create_authoritative_deadline(
#             matter_id=candidate.matter_id,
#             deadline_type=candidate.deadline_type,
#             deadline_date=candidate.deadline_date,
#             candidate_id=candidate.id,
#         )
#         await write_audit_event(
#             actor_id=reviewer_user_id,
#             action="deadline_candidate.approved",
#             entity_id=candidate_id,
#         )


# ---------------------------------------------------------------------------
# Implementation priority order (see research note §4.5, §7):
#
# 1. Legal-event and deadline-candidate schema.
# 2. Versioned rule engine with calculation traces.
# 3. Fee schedule versioning and formulas.
# 4. Marksoft public-data enrichment.
# 5. ETEBS fixture-based integration once the current spec is obtained.
# 6. External AI gateway with confidential documents blocked by default.
# 7. EPATS handoff workflow—not EPATS browser automation.
#
# The original research note's warning remains essential: all deadline
# rules require qualified Turkish IP review before production encoding.
