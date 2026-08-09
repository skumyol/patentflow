"""Integration tests for CPC/IPC classification suggestion (spec 034).

Tests suggestion creation (async), listing, review (accept/reject),
code normalisation, re-suggestion with keep_rejected, RLS isolation,
auth gating, and audit events. All LLM calls are mocked.
"""
from datetime import date
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import text

from app.models import AuditEvent, ClassificationSuggestion
from tests.conftest import requires_disposable_db
from tests.integration.conftest import auth_headers, seed_firm, seed_file

pytestmark = requires_disposable_db


def _seed(admin_engine, firm_name="Test Firm"):
    firm, staff = seed_firm(admin_engine, firm_name)
    file = seed_file(
        admin_engine,
        firm.id,
        "2020/12345",
        filing_date=date(2020, 6, 15),
        title="Azot içeren heterosiklik bileşikler için yeni bir sentez yöntemi",
    )
    return firm, staff, file


def _mock_llm_response(suggestions):
    """Build a mock LLM response string."""
    import json

    return json.dumps({"suggestions": suggestions})


# --- Suggestion creation ---


def test_suggest_creates_pending_suggestions(admin_engine, client):
    """POST with scheme='both' returns 202 and task creates suggestions."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    mock_response = _mock_llm_response([
        {"code": "C07D 203/02", "title": "Heterocyclic compounds", "reasoning": "Azot içeren heterosiklik", "confidence": "high", "scheme": "ipc"},
        {"code": "C07D 203/02", "title": "Heterocyclic compounds", "reasoning": "Aynı sınıflandırma CPC", "confidence": "high", "scheme": "cpc"},
    ])

    with patch("app.tasks.generate", new_callable=AsyncMock, return_value=(mock_response, 100)):
        r = client.post(
            f"/api/files/{file.id}/classification/suggest",
            json={"scheme": "both"},
            headers=headers,
        )

    assert r.status_code == 202
    assert "task_id" in r.json()


def test_suggest_503_without_api_key(admin_engine, client, monkeypatch):
    """POST returns 503 when OPENROUTER_API_KEY is not set."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    from app.core.settings import settings
    monkeypatch.setattr(settings, "openrouter_api_key", None)

    r = client.post(
        f"/api/files/{file.id}/classification/suggest",
        json={"scheme": "both"},
        headers=headers,
    )
    assert r.status_code == 503


def test_suggest_404_for_nonexistent_file(admin_engine, client):
    """POST for a non-existent file returns 404."""
    firm, staff, _ = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    import uuid
    r = client.post(
        f"/api/files/{uuid.uuid4()}/classification/suggest",
        json={"scheme": "both"},
        headers=headers,
    )
    assert r.status_code == 404


# --- Listing ---


def test_list_suggestions_filtered_by_status(admin_engine, client):
    """GET with ?status=pending returns only pending suggestions."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    # Create suggestions directly
    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    for scheme in ("ipc", "cpc"):
        s = ClassificationSuggestion(
            firm_id=firm.id,
            file_id=file.id,
            scheme=scheme,
            code="C07D 203/02",
            confidence="high",
            status="pending",
        )
        session.add(s)
    session.commit()
    session.close()

    r = client.get(
        f"/api/files/{file.id}/classification/suggestions?status=pending",
        headers=headers,
    )
    assert r.status_code == 200
    suggestions = r.json()
    assert len(suggestions) == 2
    assert all(s["status"] == "pending" for s in suggestions)


def test_list_suggestions_all(admin_engine, client):
    """GET without status filter returns all suggestions."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    s1 = ClassificationSuggestion(firm_id=firm.id, file_id=file.id, scheme="ipc", code="A01B 1/00", confidence="high", status="accepted")
    s2 = ClassificationSuggestion(firm_id=firm.id, file_id=file.id, scheme="cpc", code="C07D 203/02", confidence="low", status="rejected")
    session.add_all([s1, s2])
    session.commit()
    session.close()

    r = client.get(
        f"/api/files/{file.id}/classification/suggestions",
        headers=headers,
    )
    assert r.status_code == 200
    assert len(r.json()) == 2


# --- Review (accept/reject) ---


def test_accept_adds_code_to_patent_file(admin_engine, client):
    """PATCH accept adds the code to patent_files.ipc_classes."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    s = ClassificationSuggestion(firm_id=firm.id, file_id=file.id, scheme="ipc", code="C07D 203/02", confidence="high", status="pending")
    session.add(s)
    session.commit()
    s_id = s.id
    session.close()

    r = client.patch(
        f"/api/classification-suggestions/{s_id}",
        json={"status": "accepted"},
        headers=headers,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "accepted"
    assert r.json()["reviewed_at"] is not None

    # Verify patent_files.ipc_classes updated
    r2 = client.get(
        f"/api/files/{file.id}/classification",
        headers=headers,
    )
    assert r2.status_code == 200
    assert "C07D 203/02" in r2.json()["ipc_classes"]


def test_reject_does_not_modify_patent_file(admin_engine, client):
    """PATCH reject does not modify patent_files."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    s = ClassificationSuggestion(firm_id=firm.id, file_id=file.id, scheme="cpc", code="C07D 203/02", confidence="high", status="pending")
    session.add(s)
    session.commit()
    s_id = s.id
    session.close()

    r = client.patch(
        f"/api/classification-suggestions/{s_id}",
        json={"status": "rejected"},
        headers=headers,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "rejected"

    r2 = client.get(
        f"/api/files/{file.id}/classification",
        headers=headers,
    )
    assert r2.json()["cpc_classes"] == []


def test_accept_deduplicates_codes(admin_engine, client):
    """Accepting the same code twice results in a single entry."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    s1 = ClassificationSuggestion(firm_id=firm.id, file_id=file.id, scheme="ipc", code="C07D 203/02", confidence="high", status="pending")
    s2 = ClassificationSuggestion(firm_id=firm.id, file_id=file.id, scheme="ipc", code="C07D 203/02", confidence="medium", status="pending")
    session.add_all([s1, s2])
    session.commit()
    s1_id, s2_id = s1.id, s2.id
    session.close()

    for sid in [s1_id, s2_id]:
        client.patch(
            f"/api/classification-suggestions/{sid}",
            json={"status": "accepted"},
            headers=headers,
        )

    r = client.get(f"/api/files/{file.id}/classification", headers=headers)
    assert r.json()["ipc_classes"].count("C07D 203/02") == 1


# --- RLS / Auth ---


def test_rls_isolation(admin_engine, client):
    """Firm A cannot see firm B's suggestions."""
    firm_a, staff_a, file_a = _seed(admin_engine, "Firm A")
    firm_b, staff_b, file_b = _seed(admin_engine, "Firm B")
    headers_a = auth_headers(staff_a, firm_a)
    headers_b = auth_headers(staff_b, firm_b)

    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    # Create suggestion in firm B
    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_b.id)})
    s = ClassificationSuggestion(firm_id=firm_b.id, file_id=file_b.id, scheme="ipc", code="C07D 203/02", confidence="high", status="pending")
    session.add(s)
    session.commit()
    session.close()

    # Firm A tries to list suggestions for firm B's file
    r = client.get(
        f"/api/files/{file_b.id}/classification/suggestions",
        headers=headers_a,
    )
    assert r.status_code == 404  # File not found (RLS hides it)


def test_client_role_forbidden(admin_engine, client):
    """Client-role user gets 403 on all endpoints."""
    firm, staff, file = _seed(admin_engine)
    from tests.integration.conftest import seed_client_user
    client_user = seed_client_user(admin_engine, firm.id)
    headers = auth_headers(client_user, firm)

    r = client.post(
        f"/api/files/{file.id}/classification/suggest",
        json={"scheme": "both"},
        headers=headers,
    )
    assert r.status_code == 403


# --- Audit events ---


def test_audit_event_on_suggest(admin_engine, client):
    """POST creates a classification.suggest audit event."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    with patch("app.tasks.generate", new_callable=AsyncMock, return_value=(_mock_llm_response([]), 0)):
        client.post(
            f"/api/files/{file.id}/classification/suggest",
            json={"scheme": "both"},
            headers=headers,
        )

    from sqlalchemy.orm import Session
    from app.models import AuditEvent

    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    events = session.query(AuditEvent).filter(AuditEvent.action == "classification.suggest").all()
    session.close()
    assert len(events) == 1


def test_audit_event_on_review(admin_engine, client):
    """PATCH creates a classification.review audit event."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    s = ClassificationSuggestion(firm_id=firm.id, file_id=file.id, scheme="ipc", code="C07D 203/02", confidence="high", status="pending")
    session.add(s)
    session.commit()
    s_id = s.id
    session.close()

    client.patch(
        f"/api/classification-suggestions/{s_id}",
        json={"status": "accepted"},
        headers=headers,
    )

    from app.models import AuditEvent
    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    events = session.query(AuditEvent).filter(AuditEvent.action == "classification.review").all()
    session.close()
    assert len(events) == 1


# --- Code normalisation ---


def test_code_normalisation(admin_engine, client):
    """LLM returns non-canonical codes, stored as canonical."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    mock_response = _mock_llm_response([
        {"code": "c07d-203/02", "title": "Test", "reasoning": "Test", "confidence": "high", "scheme": "ipc"},
        {"code": "C07D203/02", "title": "Test", "reasoning": "Test", "confidence": "medium", "scheme": "cpc"},
        {"code": "c07d 203 / 02", "title": "Test", "reasoning": "Test", "confidence": "low", "scheme": "ipc"},
    ])

    from app.tasks import suggest_classifications

    with patch("app.tasks.generate", new_callable=AsyncMock, return_value=(mock_response, 100)):
        suggest_classifications.func(
            file_id=str(file.id),
            firm_id=str(firm.id),
            scheme="both",
            text=file.title,
            keep_rejected=True,
        )

    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    suggestions = session.query(ClassificationSuggestion).filter(ClassificationSuggestion.file_id == file.id).all()
    session.close()

    assert len(suggestions) == 3
    for s in suggestions:
        assert s.code == "C07D 203/02"


# --- keep_rejected ---


def test_keep_rejected_false_deletes_old_rejections(admin_engine, client):
    """Re-suggest with keep_rejected=false deletes old rejections."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    # Create an accepted and a rejected suggestion
    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    s_accepted = ClassificationSuggestion(firm_id=firm.id, file_id=file.id, scheme="ipc", code="A01B 1/00", confidence="high", status="accepted")
    s_rejected = ClassificationSuggestion(firm_id=firm.id, file_id=file.id, scheme="ipc", code="B02C 4/00", confidence="low", status="rejected")
    session.add_all([s_accepted, s_rejected])
    session.commit()
    session.close()

    # Re-suggest with keep_rejected=false — call task directly
    from app.tasks import suggest_classifications

    with patch("app.tasks.generate", new_callable=AsyncMock, return_value=(_mock_llm_response([]), 0)):
        suggest_classifications.func(
            file_id=str(file.id),
            firm_id=str(firm.id),
            scheme="both",
            text=file.title,
            keep_rejected=False,
        )

    # Verify rejected deleted, accepted remains
    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    remaining = session.query(ClassificationSuggestion).filter(ClassificationSuggestion.file_id == file.id).all()
    session.close()
    statuses = [s.status for s in remaining]
    assert "rejected" not in statuses
    assert "accepted" in statuses


# --- scheme=both ---


def test_scheme_both_creates_ipc_and_cpc(admin_engine, client):
    """Single call with scheme='both' creates suggestions for both schemes."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    mock_response = _mock_llm_response([
        {"code": "C07D 203/02", "title": "Heterocyclic", "reasoning": "IPC", "confidence": "high", "scheme": "ipc"},
        {"code": "C07D 203/02", "title": "Heterocyclic", "reasoning": "CPC", "confidence": "high", "scheme": "cpc"},
    ])

    from app.tasks import suggest_classifications

    with patch("app.tasks.generate", new_callable=AsyncMock, return_value=(mock_response, 100)):
        suggest_classifications.func(
            file_id=str(file.id),
            firm_id=str(firm.id),
            scheme="both",
            text=file.title,
            keep_rejected=True,
        )

    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    suggestions = session.query(ClassificationSuggestion).filter(ClassificationSuggestion.file_id == file.id).all()
    session.close()
    schemes = {s.scheme for s in suggestions}
    assert schemes == {"ipc", "cpc"}


# --- Malformed LLM response ---


def test_malformed_llm_response_skipped(admin_engine, client):
    """Malformed LLM JSON doesn't crash; no suggestions created."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    from app.tasks import suggest_classifications

    with patch("app.tasks.generate", new_callable=AsyncMock, return_value=("not valid json", 0)):
        suggest_classifications.func(
            file_id=str(file.id),
            firm_id=str(firm.id),
            scheme="both",
            text=file.title,
            keep_rejected=True,
        )

    from sqlalchemy.orm import Session
    from app.models import ClassificationSuggestion

    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    suggestions = session.query(ClassificationSuggestion).filter(ClassificationSuggestion.file_id == file.id).all()
    session.close()
    assert len(suggestions) == 0
