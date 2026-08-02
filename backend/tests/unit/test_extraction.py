"""Unit tests for the extraction parser (spec 004).

Table-driven: one fixture string in, expected ExtractedData out.
"""

from datetime import date

from app.extraction import extract


def test_extract_application_no():
    result = extract("Başvuru no: 2023/01234 hakkında")
    assert result.application_no == "2023/01234"


def test_extract_no_application_no():
    result = extract("Bu bir test metnidir.")
    assert result.application_no is None


def test_extract_dates():
    result = extract("Tarih: 15.03.2024 ve 22.04.2024")
    assert date(2024, 3, 15) in result.dates
    assert date(2024, 4, 22) in result.dates


def test_extract_invalid_date_skipped():
    result = extract("Tarih: 31.02.2024")
    assert result.dates == []


def test_extract_deadline_months():
    result = extract("İtiraz için 3 ay içinde işlem yapılmalıdır.")
    assert result.deadline_days == 90


def test_extract_deadline_days():
    result = extract("Eksiklik giderme için 30 gün içinde yanıt veriniz.")
    assert result.deadline_days == 30


def test_extract_no_deadline():
    result = extract("Bu bir bilgilendirme yazısıdır.")
    assert result.deadline_days is None


def test_extract_action_itiraz():
    result = extract("Bu yazıya itiraz edilmesi gerekmektedir.")
    assert result.action == "itiraz"


def test_extract_action_cevap():
    result = extract("Cevap verilmesi gerekmektedir.")
    assert result.action == "cevap"


def test_extract_no_action():
    result = extract("Bilgilendirme amaçlı yazı.")
    assert result.action is None


def test_extract_missing_docs():
    result = extract("Eksik evrak: vekaletname, başvuru ücreti dekontu")
    assert "vekaletname" in result.missing_docs
    assert "başvuru ücreti dekontu" in result.missing_docs


def test_extract_no_missing_docs():
    result = extract("Tüm evraklar tamamlanmıştır.")
    assert result.missing_docs == []


def test_extract_empty_string():
    result = extract("")
    assert result.application_no is None
    assert result.dates == []
    assert result.deadline_days is None
    assert result.action is None
    assert result.missing_docs == []


def test_extract_full_letter():
    text = (
        "Sayın vekil,\n\n"
        "Başvuru no: 2023/01234\n"
        "Tarih: 15.03.2024\n\n"
        "İnceleme talebi için 2 ay içinde yanıt verilmelidir.\n"
        "Eksik: tarifname, istemler\n"
    )
    result = extract(text)
    assert result.application_no == "2023/01234"
    assert date(2024, 3, 15) in result.dates
    assert result.deadline_days == 60
    assert result.action == "inceleme talebi"
    assert "tarifname" in result.missing_docs
    assert "istemler" in result.missing_docs
