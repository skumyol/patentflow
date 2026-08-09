"""Google BigQuery client for patent corpus extraction (ADR-0017 / spec 033).

Fetches TR patent bibliographic data from the public dataset
`patents-public-data.patents.publications`. Auth via
`GOOGLE_APPLICATION_CREDENTIALS` env var (GCP service account JSON).
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from app.core.settings import settings

logger = logging.getLogger(__name__)

_BQ_QUERY = """
SELECT
    publication_number,
    country_code,
    application_number,
    kind_code,
    title_localized,
    abstract_localized,
    assignee_harmonized,
    inventor_harmonized,
    ipc,
    cpc,
    filing_date,
    publication_date,
    priority_date,
    family_id
FROM `{dataset}`
WHERE country_code = '{country}'
"""

# BigQuery field names -> our column names
_FIELD_MAP = {
    "publication_number": "publication_number",
    "country_code": "country",
    "application_number": "doc_number",
    "kind_code": "kind",
    "title_localized": "title",
    "abstract_localized": "abstract",
    "assignee_harmonized": "applicants",
    "inventor_harmonized": "inventors",
    "ipc": "ipc_classes",
    "cpc": "cpc_classes",
    "filing_date": "filing_date",
    "publication_date": "publication_date",
    "priority_date": "priority_date",
    "family_id": "family_id",
}


def _extract_localized(field: Any) -> str:
    """BigQuery title_localized/abstract_localized is a STRUCT with
    language + text. Extract the English text, or the first available."""
    if field is None:
        return ""
    if isinstance(field, str):
        return field
    if isinstance(field, dict):
        return field.get("text", "")
    if isinstance(field, (list, tuple)) and len(field) > 0:
        # Array of {language, text} — prefer English, else first
        for item in field:
            if isinstance(item, dict) and item.get("language", "").startswith("en"):
                return item.get("text", "")
        first = field[0]
        if isinstance(first, dict):
            return first.get("text", "")
    return ""


def _extract_class_codes(field: Any) -> list[str]:
    """BigQuery ipc/cpc is an array of STRUCTs with class codes."""
    if field is None:
        return []
    if isinstance(field, str):
        return [field]
    if isinstance(field, (list, tuple)):
        result = []
        for item in field:
            if isinstance(item, str):
                result.append(item)
            elif isinstance(item, dict):
                code = item.get("code") or item.get("symbol") or item.get("class")
                if code:
                    result.append(code)
        return result
    return []


def _extract_names(field: Any) -> list[str]:
    """BigQuery assignee_harmonized/inventor_harmonized is an array of
    STRUCTs with name fields."""
    if field is None:
        return []
    if isinstance(field, str):
        return [field]
    if isinstance(field, (list, tuple)):
        result = []
        for item in field:
            if isinstance(item, str):
                result.append(item)
            elif isinstance(item, dict):
                name = item.get("name") or item.get("harmonized_name") or item.get("raw_name")
                if name:
                    result.append(name)
        return result
    return []


def _int_to_date(value: Any) -> date | None:
    """BigQuery returns dates as integers (e.g. 20240926 for 2024-09-26).
    Convert to a Python date object."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, int):
        s = str(value)
        if len(s) == 8:
            return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _normalize_row(row: dict) -> dict:
    """Convert a BigQuery row dict to our patent_corpus column names."""
    return {
        "publication_number": row.get("publication_number", ""),
        "country": row.get("country_code", ""),
        "doc_number": row.get("application_number", "") or "",
        "kind": row.get("kind_code"),
        "title": _extract_localized(row.get("title_localized")) or "(başlıksız)",
        "abstract": _extract_localized(row.get("abstract_localized")) or None,
        "applicants": _extract_names(row.get("assignee_harmonized")),
        "inventors": _extract_names(row.get("inventor_harmonized")),
        "ipc_classes": _extract_class_codes(row.get("ipc")),
        "cpc_classes": _extract_class_codes(row.get("cpc")),
        "filing_date": _int_to_date(row.get("filing_date")),
        "publication_date": _int_to_date(row.get("publication_date")),
        "priority_date": _int_to_date(row.get("priority_date")),
        "family_id": str(row["family_id"]) if row.get("family_id") else None,
    }


class PatentBigQueryClient:
    """Google BigQuery client for patent corpus extraction (ADR-0017).

    Uses the public dataset patents-public-data.patents.publications.
    Auth via the service account JSON key path in settings.google_application_credentials.
    """

    def __init__(self) -> None:
        from google.cloud import bigquery

        if settings.google_application_credentials:
            from google.oauth2 import service_account

            credentials = service_account.Credentials.from_service_account_file(
                settings.google_application_credentials
            )
            self._client = bigquery.Client(credentials=credentials)
        else:
            # Fall back to GOOGLE_APPLICATION_CREDENTIALS env var or
            # gcloud ADC if set in the OS environment.
            self._client = bigquery.Client()

    def fetch_patents(
        self,
        country: str | None = None,
        since: date | None = None,
        limit: int | None = None,
    ) -> list[dict]:
        """Fetch patents from BigQuery, optionally filtered by country and
        publication date. Returns a list of normalized dicts ready for
        patent_corpus upsert."""
        country = country or settings.bigquery_corpus_country
        query = _BQ_QUERY.format(
            dataset=settings.bigquery_dataset,
            country=country,
        )
        if since:
            query += f" AND publication_date >= '{since.isoformat()}'"
        query += " ORDER BY publication_date DESC"
        if limit:
            query += f" LIMIT {limit}"

        logger.info("Executing BigQuery: %s", query[:200])
        results = self._client.query(query).result()
        rows = [dict(row) for row in results]
        return [_normalize_row(r) for r in rows]
