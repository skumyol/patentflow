"""Unit tests for the extraction parser (spec 004) and rule-library
integration (spec 023).

Table-driven: one fixture string in, expected ExtractedData out.
"""

from datetime import date

from app.extraction import create_deadline_from_extraction, extract
from app.models import PatentFile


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


# --- Rule-library integration (spec 023) ---


def test_rule_derived_deadline_gets_needs_review():
    """Action matches a rule, no explicit deadline_days → deadline has
    rule_id, basis_date, offset_days, confidence='low', status='needs_review'."""
    parsed = extract("Bu yazıya itiraz edilmesi gerekmektedir. Tarih: 15.03.2024")
    assert parsed.action == "itiraz"
    assert parsed.deadline_days is None

    deadline = create_deadline_from_extraction(
        uuid_uuid(), parsed, file=None
    )
    assert deadline is not None
    assert deadline.rule_id == "itiraz"
    assert deadline.basis_date == date(2024, 3, 15)
    assert deadline.offset_days == 180
    assert deadline.confidence == "low"
    assert deadline.status == "needs_review"


def test_text_explicit_deadline_stays_pending():
    """deadline_days present → rule_id=NULL, confidence='medium', status='pending'."""
    parsed = extract("Eksiklik giderme için 30 gün içinde yanıt veriniz. Tarih: 15.03.2024")
    assert parsed.deadline_days == 30

    deadline = create_deadline_from_extraction(uuid_uuid(), parsed, file=None)
    assert deadline is not None
    assert deadline.rule_id is None
    assert deadline.confidence == "medium"
    assert deadline.status == "pending"
    assert deadline.offset_days == 30


def test_rule_derived_no_basis_date_returns_none():
    """Rule needs notification_date but OCR found no dates → no deadline."""
    parsed = extract("Bu yazıya itiraz edilmesi gerekmektedir.")
    assert parsed.action == "itiraz"
    assert parsed.dates == []

    deadline = create_deadline_from_extraction(uuid_uuid(), parsed, file=None)
    assert deadline is None


def test_filing_date_basis_from_file():
    """Rule with basis=filing_date reads the date from the PatentFile."""
    parsed = extract("İnceleme talebi için işlem yapılmalıdır.")
    assert parsed.action == "inceleme talebi"
    assert parsed.deadline_days is None
    assert parsed.dates == []

    file = PatentFile(
        id=uuid_uuid(),
        firm_id=uuid_uuid(),
        application_no="2023/01234",
        filing_date=date(2023, 6, 15),
    )
    deadline = create_deadline_from_extraction(uuid_uuid(), parsed, file=file)
    assert deadline is not None
    assert deadline.rule_id == "inceleme_talebi"
    assert deadline.basis_date == date(2023, 6, 15)
    assert deadline.due_date == date(2023, 6, 15) + __import__("datetime").timedelta(days=1095)


def test_filing_date_basis_missing_returns_none():
    """Rule with basis=filing_date but file has no filing_date → no deadline."""
    parsed = extract("İnceleme talebi için işlem yapılmalıdır.")
    file = PatentFile(
        id=uuid_uuid(),
        firm_id=uuid_uuid(),
        application_no="2023/01234",
        filing_date=None,
    )
    deadline = create_deadline_from_extraction(uuid_uuid(), parsed, file=file)
    assert deadline is None


def test_no_action_no_deadline():
    """Neither rule nor explicit period → no deadline."""
    parsed = extract("Bu bir bilgilendirme yazısıdır.")
    assert parsed.action is None
    assert parsed.deadline_days is None

    deadline = create_deadline_from_extraction(uuid_uuid(), parsed, file=None)
    assert deadline is None


def uuid_uuid():
    import uuid as _uuid
    return _uuid.uuid4()
