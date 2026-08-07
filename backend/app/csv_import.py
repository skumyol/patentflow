"""CSV import parsing + per-row validation (spec 015).

The pure parts (decoding, delimiter detection, header matching, field
extraction, date parsing, within-file duplicate detection) live here so they
get a unit test with no DB. The against-existing-files duplicate check and
the actual inserts stay in the route, which has the RLS-scoped session.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date

# The columns we recognise. Matched case-insensitively against the header row;
# anything else in the header is ignored (a Marksoft export with extra columns
# imports fine). `application_no` is the only required column.
REQUIRED_COLUMNS = ("application_no",)
OPTIONAL_COLUMNS = ("title", "filing_date", "applicant", "inventor", "ip_type")
ALL_COLUMNS = REQUIRED_COLUMNS + OPTIONAL_COLUMNS

# Header synonyms: maps a header in the CSV to the canonical column name.
# Matched case-insensitively. "ip_type" / "ip türü" / "tür" all map to
# ip_type (ADR-0008).
_HEADER_SYNONYMS: dict[str, str] = {
    "ip türü": "ip_type",
    "tür": "ip_type",
}


@dataclass
class ParsedRow:
    row_number: int  # 1-based, excluding the header
    application_no: str | None
    title: str | None
    filing_date: date | None
    applicant: str | None
    inventor: str | None
    ip_type: str | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors


def _decode(raw: bytes) -> tuple[str, str | None]:
    """UTF-8 first, cp1254 fallback for Turkish-locale exports, BOM stripped.

    Returns (text, error). A whole-file error is returned rather than raised
    so the route can shape it into the preview's top-level `error` field.
    """
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        return raw.decode("utf-8"), None
    except UnicodeDecodeError:
        try:
            return raw.decode("cp1254"), None
        except UnicodeDecodeError:
            return "", "Dosya kodlaması UTF-8 veya CP1254 olmalı."


def _detect_delimiter(sample: str) -> str:
    """`csv.Sniffer` to tell `,` from `;` (common in Turkish-locale Excel CSV
    exports). Sniffs only the first 2 KB to bound the cost; falls back to `,`
    when the sniffer is unsure rather than raising on an odd file."""
    try:
        dialect = csv.Sniffer().sniff(sample[:2048], delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        return ","


def _normalize_header(header: str) -> str:
    return header.strip().lower()


def parse_csv(raw: bytes) -> tuple[list[ParsedRow], str | None]:
    """Parse a CSV into per-row `ParsedRow` objects.

    Returns (rows, whole_file_error). A whole-file error (bad encoding, no
    `application_no` column, empty file) yields `rows=[]` and a non-None
    error. Per-row errors (empty application_no, bad date) are on each row's
    `errors` list; within-file duplicate application_no is detected here too.
    Against-existing-files duplicate detection is the route's job (needs DB).
    """
    text, decode_error = _decode(raw)
    if decode_error:
        return [], decode_error

    if not text.strip():
        return [], "Dosya boş."

    delimiter = _detect_delimiter(text)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if reader.fieldnames is None:
        return [], "Dosya boş."

    # Build header_map: normalized header → original header. Apply synonyms
    # so "IP türü" and "tür" map to "ip_type" (ADR-0008).
    header_map: dict[str, str] = {}
    for h in reader.fieldnames:
        norm = _normalize_header(h)
        canonical = _HEADER_SYNONYMS.get(norm, norm)
        header_map[canonical] = h

    if "application_no" not in header_map:
        return [], "'application_no' sütunu bulunamadı."

    rows: list[ParsedRow] = []
    seen_app_nos: dict[str, int] = {}
    for idx, raw_row in enumerate(reader, start=1):
        app_no = (raw_row.get(header_map["application_no"]) or "").strip()
        title = (raw_row.get(header_map.get("title", "")) or "").strip() if "title" in header_map else None
        applicant = (raw_row.get(header_map.get("applicant", "")) or "").strip() if "applicant" in header_map else None
        inventor = (raw_row.get(header_map.get("inventor", "")) or "").strip() if "inventor" in header_map else None
        ip_type = (raw_row.get(header_map.get("ip_type", "")) or "").strip() if "ip_type" in header_map else None
        filing_raw = (raw_row.get(header_map.get("filing_date", "")) or "").strip() if "filing_date" in header_map else ""

        errors: list[str] = []
        filing_date: date | None = None
        if filing_raw:
            try:
                filing_date = date.fromisoformat(filing_raw)
            except ValueError:
                errors.append("Tarih formatı YYYY-MM-DD olmalı.")

        if not app_no:
            errors.append("Başvuru no boş.")
        elif app_no in seen_app_nos:
            errors.append("Bu başvuru no dosyada zaten var.")
        else:
            seen_app_nos[app_no] = idx

        rows.append(
            ParsedRow(
                row_number=idx,
                application_no=app_no or None,
                title=title or None,
                filing_date=filing_date,
                applicant=applicant or None,
                inventor=inventor or None,
                ip_type=ip_type or None,
                errors=errors,
            )
        )

    return rows, None


def row_payload(row: ParsedRow) -> dict:
    """The stable payload hashed into the preview session token. Only the
    fields that get inserted, so a cosmetic change to an ignored column does
    not invalidate the token while a change to application_no/date does."""
    return {
        "application_no": row.application_no,
        "title": row.title,
        "filing_date": row.filing_date.isoformat() if row.filing_date else None,
        "applicant": row.applicant,
        "inventor": row.inventor,
    }
