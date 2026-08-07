"""Unit tests for the CSV import parser/validator (spec 015).

Pure, no DB: decoding, delimiter detection, header matching, date parsing,
and within-file duplicate detection. The against-existing-files duplicate
check and the inserts live in the integration test (they need the DB).
"""

from datetime import date

from app.csv_import import parse_csv


def _csv(text: str) -> bytes:
    return text.encode("utf-8")


def test_happy_path():
    raw = _csv(
        "application_no,title,filing_date,applicant,inventor\n"
        "2024/0001,Başlık,2026-01-15,Vekil,Buluş\n"
        "2024/0002,Diğer,2026-02-20,Vekil2,Buluş2\n"
    )
    rows, error = parse_csv(raw)
    assert error is None
    assert len(rows) == 2
    assert rows[0].valid
    assert rows[0].application_no == "2024/0001"
    assert rows[0].title == "Başlık"
    assert rows[0].filing_date == date(2026, 1, 15)
    assert rows[0].applicant == "Vekil"
    assert rows[1].valid


def test_missing_application_no_column_is_whole_file_error():
    raw = _csv("title,filing_date\nBaşlık,2026-01-15\n")
    rows, error = parse_csv(raw)
    assert rows == []
    assert "application_no" in error


def test_empty_file_is_whole_file_error():
    rows, error = parse_csv(b"")
    assert rows == []
    assert error is not None


def test_missing_application_no_value_is_invalid_row():
    raw = _csv("application_no,title\n,Başlık\n2024/0002,Diğer\n")
    rows, _ = parse_csv(raw)
    assert not rows[0].valid
    assert "Başvuru no boş." in rows[0].errors
    assert rows[1].valid


def test_bad_date_format_is_invalid_row():
    raw = _csv("application_no,filing_date\n2024/0001,12/03/2026\n")
    rows, _ = parse_csv(raw)
    assert not rows[0].valid
    assert any("YYYY-MM-DD" in e for e in rows[0].errors)


def test_duplicate_within_file_flagged_on_second_occurrence():
    raw = _csv("application_no,title\n2024/0001,A\n2024/0001,B\n")
    rows, _ = parse_csv(raw)
    assert rows[0].valid
    assert not rows[1].valid
    assert "Bu başvuru no dosyada zaten var." in rows[1].errors


def test_extra_columns_ignored():
    raw = _csv(
        "application_no,title,extra_col,marksoft_id\n2024/0001,Başlık,foo,42\n"
    )
    rows, error = parse_csv(raw)
    assert error is None
    assert rows[0].valid
    assert rows[0].application_no == "2024/0001"


def test_header_matched_case_insensitively():
    raw = _csv("APPLICATION_NO,Title,FILING_DATE\n2024/0001,Başlık,2026-01-15\n")
    rows, error = parse_csv(raw)
    assert error is None
    assert rows[0].valid
    assert rows[0].title == "Başlık"
    assert rows[0].filing_date == date(2026, 1, 15)


def test_semicolon_delimiter_detected():
    raw = _csv("application_no;title\n2024/0001;Başlık\n")
    rows, error = parse_csv(raw)
    assert error is None
    assert len(rows) == 1
    assert rows[0].application_no == "2024/0001"
    assert rows[0].title == "Başlık"


def test_utf8_bom_stripped():
    raw = b"\xef\xbb\xbf" + "application_no,title\n2024/0001,Başlık\n".encode()
    rows, error = parse_csv(raw)
    assert error is None
    assert rows[0].application_no == "2024/0001"


def test_cp1254_fallback():
    # "Başlık" with ş encoded as cp1254 (0xfe) — not valid UTF-8.
    raw = b"application_no,title\n2024/0001,Ba\xfel\xfdk\n"
    rows, error = parse_csv(raw)
    assert error is None
    assert rows[0].title == "Başlık"


def test_optional_columns_absent():
    raw = _csv("application_no\n2024/0001\n")
    rows, error = parse_csv(raw)
    assert error is None
    assert rows[0].valid
    assert rows[0].title is None
    assert rows[0].filing_date is None


# --- IP type column (ADR-0008 / spec 024) ---


def test_ip_type_column_parsed():
    raw = _csv(
        "application_no,ip_type\n2024/0001,trademark\n2024/0002,patent\n"
    )
    rows, error = parse_csv(raw)
    assert error is None
    assert rows[0].ip_type == "trademark"
    assert rows[1].ip_type == "patent"


def test_ip_type_turkish_header_synonym():
    """'IP türü' and 'tür' are accepted as synonyms for ip_type."""
    raw = _csv("application_no,IP türü\n2024/0001,trademark\n")
    rows, error = parse_csv(raw)
    assert error is None
    assert rows[0].ip_type == "trademark"


def test_ip_type_turkish_header_synonym_tur():
    raw = _csv("application_no,tür\n2024/0001,design\n")
    rows, error = parse_csv(raw)
    assert error is None
    assert rows[0].ip_type == "design"


def test_ip_type_column_absent():
    """CSV without ip_type column → ParsedRow.ip_type is None, import succeeds."""
    raw = _csv("application_no,title\n2024/0001,Başlık\n")
    rows, error = parse_csv(raw)
    assert error is None
    assert rows[0].ip_type is None


def test_map_dosya_turu_known():
    from app.etebs import map_dosya_turu

    assert map_dosya_turu("MARKA") == "trademark"
    assert map_dosya_turu("TASARIM") == "design"
    assert map_dosya_turu("PATENT") == "patent"
    assert map_dosya_turu("FAYDALI MODEL") == "utility_model"


def test_map_dosya_turu_unknown_lowercased():
    from app.etebs import map_dosya_turu

    assert map_dosya_turu("UNKNOWN") == "unknown"
    assert map_dosya_turu("SomeNewType") == "somenewtype"
