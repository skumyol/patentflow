"""Unit tests for AI draft prompt builder (spec 005).

Fixed inputs → expected prompt text per template, unknown template raises.
"""

import pytest

from app.ai_draft import UnknownTemplateError, build_prompt
from app.models import PatentFile


def _make_file(**kwargs) -> PatentFile:
    defaults = {
        "id": None,
        "firm_id": None,
        "application_no": "2023/01234",
        "title": "Test Patent",
        "status": "active",
        "filing_date": None,
        "priority_date": None,
        "applicant": "Test Corp",
        "inventor": None,
        "responsible_user_id": None,
        "created_at": None,
        "updated_at": None,
    }
    defaults.update(kwargs)
    return PatentFile(**defaults)


def test_build_prompt_itiraz():
    file = _make_file()
    prompt = build_prompt("itiraz", file, {})
    assert "itiraz" in prompt.lower()
    assert "2023/01234" in prompt
    assert "Test Patent" in prompt
    assert "Test Corp" in prompt


def test_build_prompt_savunma():
    file = _make_file()
    prompt = build_prompt("savunma", file, {})
    assert "savunma" in prompt.lower()
    assert "2023/01234" in prompt


def test_build_prompt_email():
    file = _make_file()
    prompt = build_prompt("email", file, {})
    assert "e-posta" in prompt.lower()
    assert "2023/01234" in prompt


def test_build_prompt_unknown_template():
    file = _make_file()
    with pytest.raises(UnknownTemplateError):
        build_prompt("nonexistent", file, {})


def test_build_prompt_with_params():
    file = _make_file()
    prompt = build_prompt("itiraz", file, {"key": "value"})
    assert "value" in prompt


def test_build_prompt_missing_fields():
    file = _make_file(title=None, applicant=None)
    prompt = build_prompt("itiraz", file, {})
    assert "belirtilmemiş" in prompt
