from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING

from app.deadlines import DeadlineRule, find_rule

if TYPE_CHECKING:
    from app.models import Deadline, PatentFile

_APPLICATION_NO_RE = re.compile(r"\b(\d{4}/\d{4,6})\b")
_DATE_RE = re.compile(r"\b(\d{2})\.(\d{2})\.(\d{4})\b")
_MONTHS_RE = re.compile(r"\b(\d{1,2})\s*ay\s*içinde\b", re.IGNORECASE)
_DAYS_RE = re.compile(r"\b(\d{1,3})\s*gün\s*içinde\b", re.IGNORECASE)
_ACTION_KEYWORDS = ("itiraz", "cevap", "eksiklik giderme", "inceleme talebi", "araştırma talebi")
_MISSING_DOCS_RE = re.compile(r"eksik(?:\s+evrak)?\s*:\s*(.+)", re.IGNORECASE)


@dataclass
class ExtractedData:
    application_no: str | None = None
    dates: list[date] = field(default_factory=list)
    deadline_days: int | None = None
    action: str | None = None
    missing_docs: list[str] = field(default_factory=list)


# Bumped whenever ExtractedData's shape changes -- see documents.extracted_data_version.
EXTRACTED_DATA_VERSION = 1


def extract(ocr_text: str) -> ExtractedData:
    application_no = None
    if match := _APPLICATION_NO_RE.search(ocr_text):
        application_no = match.group(1)

    dates = []
    for day, month, year in _DATE_RE.findall(ocr_text):
        try:
            dates.append(date(int(year), int(month), int(day)))
        except ValueError:
            continue  # ponytail: skip an unparseable date rather than fail the whole extraction

    deadline_days = None
    if match := _MONTHS_RE.search(ocr_text):
        deadline_days = int(match.group(1)) * 30
    elif match := _DAYS_RE.search(ocr_text):
        deadline_days = int(match.group(1))

    action = next(
        (kw for kw in _ACTION_KEYWORDS if kw in ocr_text.casefold().replace("i̇", "i")),
        None,
    )

    missing_docs = []
    if match := _MISSING_DOCS_RE.search(ocr_text):
        missing_docs = [doc.strip() for doc in match.group(1).split(",") if doc.strip()]

    return ExtractedData(
        application_no=application_no,
        dates=dates,
        deadline_days=deadline_days,
        action=action,
        missing_docs=missing_docs,
    )


def create_deadline_from_extraction(
    file_id: uuid.UUID,
    parsed: ExtractedData,
    file: PatentFile | None = None,
    *,
    db=None,
    firm_id: uuid.UUID | None = None,
) -> Deadline | None:
    """Create a Deadline from extracted data, using the rule library (spec 023).

    Decision tree (ADR-005):
    1. Action matches a rule AND no explicit deadline_days: use the rule's
       offset. Basis date comes from parsed.dates (most recent) or the file's
       filing_date/priority_date if the rule's basis requires it. If the
       basis date is missing, no deadline is created (resolved question: a
       deadline from the wrong basis is worse than no deadline). Status =
       needs_review if rule.legal_source is None, else pending. Confidence =
       low (unverified) or high (verified).
    2. deadline_days is present (text explicitly states the period): use the
       extracted days + most recent extracted date. No rule applied
       (rule_id = NULL). Status = pending. Confidence = medium.
    3. Neither: returns None.

    When ``db`` and ``firm_id`` are provided, the firm's DB-backed rules
    (spec 029) are consulted instead of the hardcoded list.
    """
    from app.models import Deadline

    # Case 2: text explicitly states the deadline period — use it directly.
    if parsed.deadline_days is not None:
        if parsed.dates:
            base_date = max(parsed.dates)
        else:
            base_date = datetime.now(UTC).date()

        due = base_date + timedelta(days=parsed.deadline_days)

        return Deadline(
            id=uuid.uuid4(),
            file_id=file_id,
            deadline_type=parsed.action or "genel",
            due_date=due,
            description=f"Çıkarılan süre: {parsed.deadline_days} gün",
            status="pending",
            rule_id=None,
            basis_date=base_date,
            offset_days=parsed.deadline_days,
            confidence="medium",
        )

    # Case 1: action matches a rule but no explicit period — use the rule.
    if db is not None and firm_id is not None:
        from app.deadlines import find_rule_for_firm
        rule = find_rule_for_firm(db, firm_id, parsed.action)
    else:
        rule = find_rule(parsed.action)
    if rule is not None:
        basis_date = _resolve_basis_date(rule, parsed, file)
        if basis_date is None:
            return None

        due = basis_date + timedelta(days=rule.offset_days)
        is_verified = rule.legal_source is not None

        return Deadline(
            id=uuid.uuid4(),
            file_id=file_id,
            deadline_type=parsed.action or "genel",
            due_date=due,
            description=rule.description_tr,
            status="pending" if is_verified else "needs_review",
            rule_id=rule.rule_id,
            basis_date=basis_date,
            offset_days=rule.offset_days,
            confidence="high" if is_verified else "low",
        )

    # Case 3: neither rule nor explicit period.
    return None


def _resolve_basis_date(
    rule: DeadlineRule,
    parsed: ExtractedData,
    file: PatentFile | None,
) -> date | None:
    """Resolve the basis date for a rule-derived deadline.

    For notification_date and publication_date, the date must come from the
    extracted dates (OCR found it in the letter). For filing_date and
    priority_date, the date comes from the patent_files row.

    Returns None if the required basis date is not available — the caller
    then creates no deadline rather than computing from the wrong basis.
    """
    if rule.basis in ("notification_date", "publication_date"):
        if not parsed.dates:
            return None
        return max(parsed.dates)

    if rule.basis == "filing_date":
        return file.filing_date if file is not None else None

    if rule.basis == "priority_date":
        return file.priority_date if file is not None else None

    return None
