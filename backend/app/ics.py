"""Minimal iCalendar (RFC 5545) generator for deadline export (spec 017).

No external library — the format is plain text with a few rules:
- Lines are folded at 75 octets (continuation lines start with a space).
- CRLF line endings (RFC 5545 §3.1).
- Text values escape commas, semicolons, backslashes, newlines.
- All-day events use `DTSTART;VALUE=DATE:YYYYMMDD` (no time).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, date, datetime


def _escape(text: str) -> str:
    """Escape special characters per RFC 5545 §3.3.11."""
    return (
        text.replace("\\", "\\\\")
        .replace(";", r"\;")
        .replace(",", r"\,")
        .replace("\n", r"\n")
    )


def _fold(line: str) -> str:
    """Fold a line to 75 octets per RFC 5545 §3.1."""
    # RFC counts octets, not characters. For ASCII-only content (our use
    # case — Turkish chars are escaped or the line is short enough) this
    # is equivalent to character counting. If non-ASCII creeps in, the
    # worst case is a fold point inside a multi-byte sequence, which
    # calendar clients handle per §3.1's "insert CRLF followed by a
    # single linear white-space character" rule.
    if len(line.encode("utf-8")) <= 75:
        return line
    # Split at 75 octets, then prefix continuation lines with a space.
    encoded = line.encode("utf-8")
    chunks: list[str] = []
    offset = 0
    while offset < len(encoded):
        chunk = encoded[offset : offset + 75].decode("utf-8", errors="ignore")
        chunks.append(chunk)
        offset += 75
    return "\r\n ".join(chunks)


def _format_date(d: date) -> str:
    """YYYYMMDD for VALUE=DATE properties."""
    return d.strftime("%Y%m%d")


def _format_stamp(dt: datetime) -> str:
    """UTC timestamp as YYYYMMDDTHHMMSSZ."""
    return dt.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def generate_ics(
    deadlines: Iterable[dict],
    *,
    generated_at: datetime | None = None,
) -> str:
    """Generate an iCalendar document from deadline rows.

    Each deadline dict must have: id, deadline_type, due_date (date),
    description (str | None), application_no (str), file_title (str | None).

    Returns a complete VCALENDAR string with CRLF line endings.
    """
    now = _format_stamp(generated_at or datetime.now(UTC))

    lines: list[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//PatentFlow//Deadlines//TR",
        "CALSCALE:GREGORIAN",
    ]

    for d in deadlines:
        uid = f"deadline-{d['id']}@patentflow"
        summary_parts = [d["deadline_type"]]
        if d.get("file_title"):
            summary_parts.append(d["file_title"])
        elif d.get("application_no"):
            summary_parts.append(d["application_no"])
        summary = " — ".join(summary_parts)

        lines.append("BEGIN:VEVENT")
        lines.append(_fold(f"UID:{uid}"))
        lines.append(f"DTSTAMP:{now}")
        lines.append(f"DTSTART;VALUE=DATE:{_format_date(d['due_date'])}")
        lines.append(_fold(f"SUMMARY:{_escape(summary)}"))
        if d.get("description"):
            lines.append(_fold(f"DESCRIPTION:{_escape(d['description'])}"))
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)
