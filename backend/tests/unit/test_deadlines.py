"""Unit tests for deadline creation from extraction (spec 004).

Deadline created / not created based on parsed.deadline_days.
"""

import uuid
from datetime import UTC, date, datetime, timedelta

from app.extraction import ExtractedData, create_deadline_from_extraction


def test_no_deadline_when_days_none():
    parsed = ExtractedData(deadline_days=None)
    result = create_deadline_from_extraction(uuid.uuid4(), parsed)
    assert result is None


def test_deadline_created_with_days():
    parsed = ExtractedData(deadline_days=30, action="itiraz")
    result = create_deadline_from_extraction(uuid.uuid4(), parsed)
    assert result is not None
    assert result.deadline_type == "itiraz"
    assert result.status == "pending"


def test_deadline_uses_latest_date():
    parsed = ExtractedData(
        deadline_days=60,
        dates=[date(2024, 1, 15), date(2024, 3, 20)],
    )
    result = create_deadline_from_extraction(uuid.uuid4(), parsed)
    assert result is not None
    assert result.due_date == date(2024, 3, 20) + timedelta(days=60)


def test_deadline_no_dates_uses_today():
    parsed = ExtractedData(deadline_days=30, dates=[])
    result = create_deadline_from_extraction(uuid.uuid4(), parsed)
    assert result is not None
    # The app deliberately anchors "today" to UTC (timezone-independent,
    # the right call for a backend) -- date.today() reads the local system
    # clock instead, so this test was flaky for roughly a third of the day
    # in any UTC+ timezone, right at the UTC date boundary. Match the same
    # reference the app actually uses.
    today_utc = datetime.now(UTC).date()
    assert result.due_date == today_utc + timedelta(days=30)


def test_deadline_default_type_when_no_action():
    parsed = ExtractedData(deadline_days=30, action=None)
    result = create_deadline_from_extraction(uuid.uuid4(), parsed)
    assert result is not None
    assert result.deadline_type == "genel"
