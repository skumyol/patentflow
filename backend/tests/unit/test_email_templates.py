"""Unit tests for email template rendering (spec 020 / ADR-0015)."""

import pytest

from app.email_templates import render_template


def test_render_deadline_reminder():
    subject, body, html_body = render_template(
        "deadline_reminder",
        deadline_type="itiraz",
        application_no="2023/01234",
        due_date="2026-09-15",
        days_until_due=7,
        description="Yayına karşı itiraz süresi",
    )
    assert "itiraz" in subject
    assert "2023/01234" in subject
    assert "2023/01234" in body
    assert "2026-09-15" in body
    assert "7" in body
    assert "Yayına karşı itiraz süresi" in body
    # HTML body should be present (ADR-0015)
    assert html_body is not None
    assert "2023/01234" in html_body
    assert "2026-09-15" in html_body
    assert "<html" in html_body
    assert "PatentFlow TR" in html_body


def test_render_deadline_overdue():
    subject, body, html_body = render_template(
        "deadline_overdue",
        deadline_type="cevap",
        application_no="2024/05678",
        due_date="2026-08-01",
        days_overdue=6,
        description="Tebligata karşı cevap",
    )
    assert "GECİKMİŞ" in subject
    assert "cevap" in subject
    assert "6" in body
    assert "2024/05678" in body
    # HTML body should be present (ADR-0015)
    assert html_body is not None
    assert "2024/05678" in html_body
    assert "6" in html_body
    assert "GECİKMİŞ" not in html_body  # overdue styling is in HTML, not the word
    assert "Acilen" in html_body


def test_unknown_template_raises():
    with pytest.raises(KeyError, match="Unknown email template"):
        render_template("nonexistent", foo="bar")


def test_missing_kwarg_raises():
    with pytest.raises(KeyError):
        render_template("deadline_reminder", deadline_type="itiraz")
