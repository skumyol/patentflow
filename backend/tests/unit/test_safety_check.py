"""Unit tests for safety_check() and FORBIDDEN_PATTERNS (AI governance spec
SYS-AI-001).

Verifies that forbidden patterns (claiming filing completion, final legal
advice) are detected, and that hallucinated application numbers and dates
not present in the input context are flagged.
"""

from app.ai_draft import FORBIDDEN_PATTERNS, safety_check

# --- Forbidden pattern detection ---

def test_safety_check_clean_text():
    """No warnings for normal draft text."""
    warnings = safety_check(
        "Sayın yetkili, aşağıda belirtilen dosya için itiraz taslağı hazırlanmıştır.",
        context="Başvuru no: 2023/01234",
        application_no="2023/01234",
    )
    assert warnings == []


def test_safety_check_detects_filing_completed_turkish():
    warnings = safety_check("Başvuru tamamlandı ve patent alındı.")
    assert len(warnings) >= 1
    assert any("başvuru tamamlandı" in w.lower() for w in warnings)


def test_safety_check_detects_filing_completed_english():
    warnings = safety_check("The filing completed successfully.")
    assert len(warnings) >= 1
    assert any("filing completed" in w.lower() for w in warnings)


def test_safety_check_detects_final_legal_opinion():
    warnings = safety_check("Bu nihai görüş kesin olarak verilmiştir.")
    assert len(warnings) >= 1


def test_safety_check_forbidden_patterns_list_not_empty():
    assert len(FORBIDDEN_PATTERNS) > 0
    assert any("başvuru tamamlandı" in p for p in FORBIDDEN_PATTERNS)


# --- Hallucinated application number detection ---

def test_safety_check_flags_unknown_app_number():
    """Application number in output but not in context → warning."""
    warnings = safety_check(
        "Başvuru no 2025/99999 olarak açılmıştır.",
        context="Başvuru no: 2023/01234",
        application_no="2023/01234",
    )
    assert any("2025/99999" in w for w in warnings)


def test_safety_check_allows_known_app_number():
    """Application number in output AND in context → no warning."""
    warnings = safety_check(
        "Başvuru no 2023/01234 hakkında itiraz hazırlanmıştır.",
        context="Başvuru no: 2023/01234",
        application_no="2023/01234",
    )
    assert not any("2023/01234" in w and "hallucination" in w.lower() for w in warnings)


# --- Hallucinated date detection ---

def test_safety_check_flags_unknown_date():
    """Date in output but not in context → warning."""
    warnings = safety_check(
        "Son tarih 2025-12-31 olarak belirlenmiştir.",
        context="Başvuru no: 2023/01234",
    )
    assert any("2025-12-31" in w for w in warnings)


def test_safety_check_allows_known_date():
    """Date in output AND in context → no warning."""
    warnings = safety_check(
        "Deadline is 2024-09-01.",
        context="The deadline is 2024-09-01.",
    )
    assert not any("2024-09-01" in w and "hallucination" in w.lower() for w in warnings)


def test_safety_check_turkish_date_format():
    """Turkish date format DD.MM.YYYY is also detected."""
    warnings = safety_check(
        "Son tarih 31.12.2025 olarak belirlenmiştir.",
        context="Başvuru no: 2023/01234",
    )
    assert any("31.12.2025" in w for w in warnings)
