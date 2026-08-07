"""Unit tests for the iCalendar generator (spec 017).

Tests the generator function directly — no HTTP, no database. The
endpoint test (auth, RLS scoping) is in the integration test layer.
"""

from datetime import UTC, date, datetime

from app.ics import generate_ics


class TestGenerateICS:
    def test_empty_deadlines(self):
        ics = generate_ics([])
        assert "BEGIN:VCALENDAR" in ics
        assert "END:VCALENDAR" in ics
        assert "VEVENT" not in ics

    def test_single_event(self):
        ics = generate_ics([
            {
                "id": "abc-123",
                "deadline_type": "itiraz",
                "due_date": date(2026, 9, 1),
                "description": "İtiraz süresi",
                "application_no": "2026/12345",
                "file_title": "Örnek buluş",
            }
        ])
        assert "BEGIN:VEVENT" in ics
        assert "END:VEVENT" in ics
        assert "UID:deadline-abc-123@patentflow" in ics
        assert "DTSTART;VALUE=DATE:20260901" in ics
        assert "SUMMARY:itiraz — Örnek buluş" in ics
        assert "DESCRIPTION:İtiraz süresi" in ics

    def test_no_description_omits_line(self):
        ics = generate_ics([
            {
                "id": "abc-456",
                "deadline_type": "yenileme",
                "due_date": date(2026, 10, 1),
                "description": None,
                "application_no": "2026/67890",
                "file_title": None,
            }
        ])
        assert "DESCRIPTION" not in ics
        # Falls back to application_no when no title
        assert "SUMMARY:yenileme — 2026/67890" in ics

    def test_uids_stable_across_exports(self):
        deadlines = [
            {
                "id": "stable-id-1",
                "deadline_type": "itiraz",
                "due_date": date(2026, 9, 1),
                "description": "Test",
                "application_no": "2026/001",
                "file_title": "A",
            },
            {
                "id": "stable-id-2",
                "deadline_type": "cevap",
                "due_date": date(2026, 9, 15),
                "description": "Test 2",
                "application_no": "2026/002",
                "file_title": "B",
            },
        ]
        ics1 = generate_ics(deadlines)
        ics2 = generate_ics(deadlines)
        # Same UIDs means a calendar client updates rather than duplicates
        assert ics1 == ics2

    def test_multiple_events(self):
        ics = generate_ics([
            {
                "id": "id-1",
                "deadline_type": "itiraz",
                "due_date": date(2026, 9, 1),
                "description": None,
                "application_no": "2026/001",
                "file_title": None,
            },
            {
                "id": "id-2",
                "deadline_type": "cevap",
                "due_date": date(2026, 9, 15),
                "description": None,
                "application_no": "2026/002",
                "file_title": None,
            },
        ])
        assert ics.count("BEGIN:VEVENT") == 2
        assert ics.count("END:VEVENT") == 2

    def test_special_characters_escaped(self):
        ics = generate_ics([
            {
                "id": "id-escape",
                "deadline_type": "itiraz",
                "due_date": date(2026, 9, 1),
                "description": "Comma, semicolon; backslash\\ newline\n",
                "application_no": "2026/001",
                "file_title": "Test, Inc.",
            }
        ])
        # Commas and semicolons in text values must be escaped
        assert r"\," in ics
        assert r"\;" in ics
        assert r"\\" in ics
        assert r"\n" in ics

    def test_crlf_line_endings(self):
        ics = generate_ics([
            {
                "id": "crlf-test",
                "deadline_type": "test",
                "due_date": date(2026, 9, 1),
                "description": None,
                "application_no": "2026/001",
                "file_title": None,
            }
        ])
        assert "\r\n" in ics
        # No bare LF without preceding CR
        for line in ics.split("\r\n"):
            assert "\n" not in line or line.endswith("\r")

    def test_custom_generated_at(self):
        dt = datetime(2026, 8, 7, 12, 0, 0, tzinfo=UTC)
        ics = generate_ics(
            [
                {
                    "id": "stamp-test",
                    "deadline_type": "test",
                    "due_date": date(2026, 9, 1),
                    "description": None,
                    "application_no": "2026/001",
                    "file_title": None,
                }
            ],
            generated_at=dt,
        )
        assert "DTSTAMP:20260807T120000Z" in ics

    def test_long_summary_folded(self):
        """RFC 5545 requires lines to be folded at 75 octets."""
        long_title = "A" * 100
        ics = generate_ics([
            {
                "id": "fold-test",
                "deadline_type": "itiraz",
                "due_date": date(2026, 9, 1),
                "description": None,
                "application_no": "2026/001",
                "file_title": long_title,
            }
        ])
        # The SUMMARY line should contain a fold (CRLF + space)
        lines = ics.split("\r\n")
        summary_lines = [l for l in lines if "SUMMARY" in l or l.startswith(" ")]
        # At least one continuation line (starts with space)
        assert any(l.startswith(" ") for l in lines)
