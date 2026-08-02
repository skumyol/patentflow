"""Unit tests for deadline creation from extraction (spec 004).

Deadline created / not created based on parsed.deadline_days.
"""

import uuid
from datetime import date, timedelta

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
    today = date.today()
    assert result.due_date.toordinal() >= today.toordinal() + 30


def test_deadline_default_type_when_no_action():
    parsed = ExtractedData(deadline_days=30, action=None)
    result = create_deadline_from_extraction(uuid.uuid4(), parsed)
    assert result is not None
    assert result.deadline_type == "genel"
