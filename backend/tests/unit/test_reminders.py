"""Unit tests for the deadline reminder engine (spec 021 / ADR-0016).

Tests the reminder-matching logic and deduplication without a database —
the integration tests cover the full task path with RLS. Also tests
SMS reminder level parsing (ADR-0016) and per-firm reminder cadence
(spec 038).
"""

from datetime import date
from unittest.mock import MagicMock

import pytest

from app.reminders import (
    _match_reminder_level,
    get_reminder_days,
    get_sms_reminder_levels,
)


class TestGetReminderDays:
    def test_default_parse(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.reminder_days", "30,14,7,1")
        assert get_reminder_days() == [30, 14, 7, 1]

    def test_whitespace_tolerant(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.reminder_days", " 30 , 14 , 7 ")
        assert get_reminder_days() == [30, 14, 7]

    def test_single_value(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.reminder_days", "7")
        assert get_reminder_days() == [7]

    def test_invalid_entries_dropped(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.reminder_days", "30,abc,7")
        assert get_reminder_days() == [30, 7]

    def test_empty_string(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.reminder_days", "")
        assert get_reminder_days() == []


class TestGetSmsReminderLevels:
    def test_default_parse(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.sms_reminder_levels", "7,1")
        assert get_sms_reminder_levels() == [7, 1]

    def test_whitespace_tolerant(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.sms_reminder_levels", " 7 , 1 ")
        assert get_sms_reminder_levels() == [7, 1]

    def test_single_value(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.sms_reminder_levels", "7")
        assert get_sms_reminder_levels() == [7]

    def test_invalid_entries_dropped(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.sms_reminder_levels", "7,abc,1")
        assert get_sms_reminder_levels() == [7, 1]

    def test_empty_string(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.sms_reminder_levels", "")
        assert get_sms_reminder_levels() == []


class TestPerFirmReminderDays:
    """Per-firm reminder cadence (spec 038)."""

    def _firm(self, reminder_days=None):
        firm = MagicMock()
        firm.reminder_days = reminder_days
        return firm

    def test_uses_firm_column_when_set(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.reminder_days", "30,14,7,1")
        firm = self._firm(reminder_days="60,30,14,7,1")
        assert get_reminder_days(firm) == [60, 30, 14, 7, 1]

    def test_falls_back_to_global_when_null(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.reminder_days", "30,14,7,1")
        firm = self._firm(reminder_days=None)
        assert get_reminder_days(firm) == [30, 14, 7, 1]

    def test_falls_back_to_global_when_firm_none(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.reminder_days", "30,14,7,1")
        assert get_reminder_days(None) == [30, 14, 7, 1]


class TestPerFirmSmsReminderLevels:
    """Per-firm SMS reminder levels (spec 038)."""

    def _firm(self, sms_reminder_levels=None):
        firm = MagicMock()
        firm.sms_reminder_levels = sms_reminder_levels
        return firm

    def test_uses_firm_column_when_set(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.sms_reminder_levels", "7,1")
        firm = self._firm(sms_reminder_levels="14,7,1")
        assert get_sms_reminder_levels(firm) == [14, 7, 1]

    def test_falls_back_to_global_when_null(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.sms_reminder_levels", "7,1")
        firm = self._firm(sms_reminder_levels=None)
        assert get_sms_reminder_levels(firm) == [7, 1]

    def test_falls_back_to_global_when_firm_none(self, monkeypatch):
        monkeypatch.setattr("app.reminders.settings.sms_reminder_levels", "7,1")
        assert get_sms_reminder_levels(None) == [7, 1]


class TestMatchReminderLevel:
    DAYS = [30, 14, 7, 1]

    def test_30_days_before(self):
        assert _match_reminder_level(30, self.DAYS) == 30

    def test_7_days_before(self):
        assert _match_reminder_level(7, self.DAYS) == 7

    def test_1_day_before(self):
        assert _match_reminder_level(1, self.DAYS) == 1

    def test_non_matching_day(self):
        assert _match_reminder_level(10, self.DAYS) is None

    def test_day_zero(self):
        # Due today — not a reminder level (0 is not in the list).
        assert _match_reminder_level(0, self.DAYS) is None

    def test_first_overdue_day(self):
        assert _match_reminder_level(-1, self.DAYS) == -1

    def test_weekly_escalation_7_days_overdue(self):
        assert _match_reminder_level(-7, self.DAYS) == 7

    def test_weekly_escalation_14_days_overdue(self):
        assert _match_reminder_level(-14, self.DAYS) == 14

    def test_non_escalation_day_3_days_overdue(self):
        assert _match_reminder_level(-3, self.DAYS) is None

    def test_non_escalation_day_8_days_overdue(self):
        assert _match_reminder_level(-8, self.DAYS) is None

    def test_non_escalation_day_10_days_overdue(self):
        assert _match_reminder_level(-10, self.DAYS) is None
