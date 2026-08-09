"""Unit tests for corpus sync and BigQuery data normalization (spec 033).

Tests BigQuery row normalization, keyword extraction, and Espacenet URL
construction. Does not hit real BigQuery or OpenRouter — all external
calls are mocked.
"""

from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from app.bigquery import (
    _extract_class_codes,
    _extract_localized,
    _extract_names,
    _int_to_date,
    _normalize_row,
)
from app.tasks import _espacenet_url, _simple_keyword_extract


# --- BigQuery row normalization ---


def test_extract_localized_english():
    """Extracts English text from BigQuery localized struct."""
    field = [{"language": "en", "text": "Method for data processing"}, {"language": "tr", "text": "Veri işleme yöntemi"}]
    assert _extract_localized(field) == "Method for data processing"


def test_extract_localized_fallback_first():
    """Falls back to first available language if no English."""
    field = [{"language": "de", "text": "Datenverarbeitungsverfahren"}]
    assert _extract_localized(field) == "Datenverarbeitungsverfahren"


def test_extract_localized_none():
    """Returns empty string for None."""
    assert _extract_localized(None) == ""


def test_extract_class_codes_list():
    """Extracts class codes from BigQuery ipc/cpc struct array."""
    field = [{"code": "G06F"}, {"code": "H04L"}]
    assert _extract_class_codes(field) == ["G06F", "H04L"]


def test_extract_class_codes_empty():
    """Returns empty list for None."""
    assert _extract_class_codes(None) == []


def test_extract_names_list():
    """Extracts names from BigQuery assignee/inventor struct array."""
    field = [{"name": "ACME Corp"}, {"name": "John Doe"}]
    assert _extract_names(field) == ["ACME Corp", "John Doe"]


def test_normalize_row():
    """Normalizes a BigQuery row to our column names."""
    bq_row = {
        "publication_number": "TR-2018-00001-A",
        "country_code": "TR",
        "application_number": "2018/00001",
        "kind_code": "A",
        "title_localized": [{"language": "en", "text": "Data processing method"}],
        "abstract_localized": [{"language": "en", "text": "A method for processing data."}],
        "assignee_harmonized": [{"name": "ACME Corp"}],
        "inventor_harmonized": [{"name": "Jane Doe"}],
        "ipc": [{"code": "G06F"}],
        "cpc": [{"code": "G06F17/00"}],
        "filing_date": 20180115,
        "publication_date": 20190120,
        "priority_date": 20180115,
        "family_id": "12345",
    }
    result = _normalize_row(bq_row)
    assert result["publication_number"] == "TR-2018-00001-A"
    assert result["country"] == "TR"
    assert result["doc_number"] == "2018/00001"
    assert result["title"] == "Data processing method"
    assert result["abstract"] == "A method for processing data."
    assert result["applicants"] == ["ACME Corp"]
    assert result["inventors"] == ["Jane Doe"]
    assert result["ipc_classes"] == ["G06F"]
    assert result["cpc_classes"] == ["G06F17/00"]
    assert result["filing_date"] == date(2018, 1, 15)
    assert result["publication_date"] == date(2019, 1, 20)
    assert result["priority_date"] == date(2018, 1, 15)
    assert result["family_id"] == "12345"


def test_normalize_row_missing_fields():
    """Handles missing fields gracefully."""
    bq_row = {
        "publication_number": "TR-2020-00002-A",
        "country_code": "TR",
    }
    result = _normalize_row(bq_row)
    assert result["publication_number"] == "TR-2020-00002-A"
    assert result["title"] == "(başlıksız)"
    assert result["abstract"] is None
    assert result["applicants"] == []
    assert result["ipc_classes"] == []


# --- Keyword extraction ---


def test_simple_keyword_extract():
    """Extracts top keywords from text, excluding stop words."""
    text = "Bu buluş bir veri işleme yöntemi ve sistem ile ilgilidir. Veri işleme yöntemi verileri analiz eder."
    keywords = _simple_keyword_extract(text, top_n=5)
    assert "veri" in keywords
    assert "işleme" in keywords
    assert "yöntemi" in keywords
    # Stop words should be excluded
    assert "bir" not in keywords
    assert "bu" not in keywords
    assert "ile" not in keywords


def test_simple_keyword_extract_empty():
    """Returns empty list for empty text."""
    assert _simple_keyword_extract("") == []


# --- BigQuery date conversion ---


def test_int_to_date_8digit():
    """Converts BigQuery integer date (YYYYMMDD) to date object."""
    assert _int_to_date(20240926) == date(2024, 9, 26)


def test_int_to_date_none():
    """Returns None for None input."""
    assert _int_to_date(None) is None


def test_int_to_date_string():
    """Parses ISO date strings."""
    assert _int_to_date("2024-09-26") == date(2024, 9, 26)


# --- Espacenet URL ---


def test_espacenet_url():
    """Constructs Espacenet URL from publication number."""
    url = _espacenet_url("TR-2018-00001-A")
    assert "TR-2018-00001-A" in url
    assert url.startswith("https://worldwide.espacenet.com/patent/search")
