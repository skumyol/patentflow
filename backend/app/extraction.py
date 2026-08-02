from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models import Deadline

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
    file_id: uuid.UUID, parsed: ExtractedData
) -> Deadline | None:
    """Returns None (no deadline row) if parsed.deadline_days is None.
    Uses the most recent date in parsed.dates as the base, or today
    if no dates were extracted."""
    from app.models import Deadline

    if parsed.deadline_days is None:
        return None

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
        description=(
            f"Çıkarılan süre: {parsed.deadline_days} gün"
            if parsed.deadline_days
            else None
        ),
        status="pending",
    )
