"""Integration tests for claim comparison assistant (spec 035).

Tests comparison creation (async), listing, retrieval with elements,
notes update, source snippet verification, RLS isolation, auth gating,
and audit events. All LLM calls are mocked.
"""
import json
import uuid
from datetime import date
from unittest.mock import AsyncMock, patch

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import AuditEvent, ClaimComparison, ClaimComparisonElement, Document
from tests.conftest import requires_disposable_db
from tests.integration.conftest import auth_headers, seed_file, seed_firm

pytestmark = requires_disposable_db


def _seed(admin_engine, firm_name="Test Firm"):
    firm, staff = seed_firm(admin_engine, firm_name)
    file = seed_file(
        admin_engine,
        firm.id,
        "2020/12345",
        filing_date=date(2020, 6, 15),
        title="Görüntü işleme yöntemi ve cihazı",
    )
    # Seed a prior-art document with OCR text
    session = Session(admin_engine, expire_on_commit=False)
    session.execute(
        text("SELECT set_config('app.firm_id', :fid, true)"),
        {"fid": str(firm.id)},
    )
    doc = Document(
        id=uuid.uuid4(),
        firm_id=firm.id,
        file_id=file.id,
        document_type="prior_art",
        original_filename="prior_art.pdf",
        storage_key="test/prior_art.pdf",
        processed_status="processed",
        ocr_text=(
            "Bu buluş, bir görüntü işleme sistemi ile ilgilidir. "
            "Sistem, bir görüntü yakalama birimi ve bir işleme birimi içerir. "
            "İşleme birimi, yakalanan görüntüyü dijital formata dönüştürür. "
            "Sistem ayrıca bir bellek birimi içerir. "
            "Bellek birimi, işlenen görüntü verilerini saklar."
        ),
    )
    session.add(doc)
    session.commit()
    session.close()
    return firm, staff, file, doc


def _mock_decomp_response(elements):
    """Build a mock LLM decomposition response."""
    return json.dumps({"elements": elements}, ensure_ascii=False)


def _mock_compare_response(results):
    """Build a mock LLM comparison response."""
    return json.dumps({"results": results}, ensure_ascii=False)


# --- Creation ---


def test_create_comparison_returns_pending(admin_engine, client):
    """POST with valid data returns 201 and status='pending'."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    with patch("app.routers.claim_comparison.run_claim_comparison") as mock_task:
        r = client.post(
            f"/api/files/{file.id}/claim-comparisons",
            json={
                "claim_text": "Bir görüntü işleme sistemi olup, bir görüntü yakalama birimi ve bir işleme birimi içeren bir sistem.",
                "claim_label": "İstem 1",
                "prior_art_document_id": str(doc.id),
            },
            headers=headers,
        )

    assert r.status_code == 201
    data = r.json()
    assert data["status"] == "pending"
    assert data["claim_label"] == "İstem 1"
    assert data["elements"] == []
    mock_task.defer.assert_called_once()


def test_create_503_without_api_key(admin_engine, client, monkeypatch):
    """POST returns 503 when OPENROUTER_API_KEY is not set."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    from app.core.settings import settings
    monkeypatch.setattr(settings, "openrouter_api_key", None)

    r = client.post(
        f"/api/files/{file.id}/claim-comparisons",
        json={
            "claim_text": "Bir görüntü işleme sistemi olup, bir görüntü yakalama birimi ve bir işleme birimi içeren bir sistem.",
            "claim_label": "İstem 1",
            "prior_art_document_id": str(doc.id),
        },
        headers=headers,
    )
    assert r.status_code == 503


def test_create_422_for_short_claim(admin_engine, client):
    """POST with claim_text < 50 chars returns 422."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    r = client.post(
        f"/api/files/{file.id}/claim-comparisons",
        json={
            "claim_text": "Kısa istem",
            "claim_label": "İstem 1",
            "prior_art_document_id": str(doc.id),
        },
        headers=headers,
    )
    assert r.status_code == 422


def test_create_404_for_nonexistent_document(admin_engine, client):
    """POST with invalid document_id returns 404."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    r = client.post(
        f"/api/files/{file.id}/claim-comparisons",
        json={
            "claim_text": "Bir görüntü işleme sistemi olup, bir görüntü yakalama birimi ve bir işleme birimi içeren bir sistem.",
            "claim_label": "İstem 1",
            "prior_art_document_id": str(uuid.uuid4()),
        },
        headers=headers,
    )
    assert r.status_code == 404


# --- Listing ---


def test_list_comparisons(admin_engine, client):
    """GET lists comparisons for the file, newest first."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    # Create two comparisons directly
    session = Session(admin_engine, expire_on_commit=False)
    session.execute(
        text("SELECT set_config('app.firm_id', :fid, true)"),
        {"fid": str(firm.id)},
    )
    c1 = ClaimComparison(
        firm_id=firm.id,
        file_id=file.id,
        claim_text="İstem 1 metni yeterli uzunlukta olmalıdır.",
        prior_art_document_id=doc.id,
        claim_label="İstem 1",
        created_by=staff.id,
    )
    c2 = ClaimComparison(
        firm_id=firm.id,
        file_id=file.id,
        claim_text="İstem 2 metni de yeterli uzunlukta olmalıdır.",
        prior_art_document_id=doc.id,
        claim_label="İstem 2",
        created_by=staff.id,
    )
    session.add_all([c1, c2])
    session.commit()
    session.close()

    r = client.get(
        f"/api/files/{file.id}/claim-comparisons",
        headers=headers,
    )
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 2
    # Both comparisons should be returned
    labels = {d["claim_label"] for d in data}
    assert labels == {"İstem 1", "İstem 2"}


# --- Get with elements ---


def _seed_completed_comparison(admin_engine, firm_id, staff_id, file_id, doc_id):
    """Create a completed comparison with elements directly in the DB."""
    session = Session(admin_engine, expire_on_commit=False)
    session.execute(
        text("SELECT set_config('app.firm_id', :fid, true)"),
        {"fid": str(firm_id)},
    )
    comparison = ClaimComparison(
        firm_id=firm_id,
        file_id=file_id,
        claim_text="Bir görüntü işleme sistemi olup, bir görüntü yakalama birimi ve bir işleme birimi içeren bir sistem.",
        prior_art_document_id=doc_id,
        claim_label="İstem 1",
        status="completed",
        model_used="test-model",
        created_by=staff_id,
    )
    session.add(comparison)
    session.flush()

    elements = [
        ClaimComparisonElement(
            firm_id=firm_id,
            comparison_id=comparison.id,
            element_text="Görüntü yakalama birimi",
            sort_order=0,
            verdict="found",
            confidence="high",
            source_snippet="Sistem, bir görüntü yakalama birimi",
            reasoning="Önceki sanatta açıkça belirtilmiş",
        ),
        ClaimComparisonElement(
            firm_id=firm_id,
            comparison_id=comparison.id,
            element_text="İşleme birimi",
            sort_order=1,
            verdict="found",
            confidence="high",
            source_snippet="bir işleme birimi içerir",
            reasoning="Açıkça ifadesi mevcut",
        ),
        ClaimComparisonElement(
            firm_id=firm_id,
            comparison_id=comparison.id,
            element_text="Bellek birimi",
            sort_order=2,
            verdict="not_found",
            confidence="low",
            source_snippet=None,
            reasoning="Önceki sanatta bulunamadı",
        ),
    ]
    session.add_all(elements)
    session.commit()
    session.close()
    return comparison


def test_get_comparison_with_elements(admin_engine, client):
    """GET /{id} returns the comparison with all elements sorted."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)
    comparison = _seed_completed_comparison(
        admin_engine, firm.id, staff.id, file.id, doc.id
    )

    r = client.get(
        f"/api/claim-comparisons/{comparison.id}",
        headers=headers,
    )
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "completed"
    assert len(data["elements"]) == 3
    assert data["elements"][0]["sort_order"] == 0
    assert data["elements"][0]["verdict"] == "found"
    assert data["elements"][2]["verdict"] == "not_found"
    assert data["elements"][2]["source_snippet"] is None


# --- Source snippet verification ---


def test_element_source_snippet_verified(admin_engine, client):
    """Task strips hallucinated snippets not in the prior-art text."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    decomp = _mock_decomp_response([
        {"text": "Görüntü yakalama birimi", "order": 1},
    ])
    # LLM returns a snippet that is NOT in the prior art text
    compare = _mock_compare_response([
        {
            "order": 1,
            "verdict": "found",
            "confidence": "high",
            "source_snippet": "HALLUCINATED TEXT NOT IN DOCUMENT",
            "reasoning": "Yanlış alıntı",
            "argument_opportunity": None,
        },
    ])

    responses = [decomp, compare]

    def mock_generate(prompt, **kwargs):
        return (responses.pop(0), 100)

    with patch("app.tasks.generate", new_callable=AsyncMock, side_effect=mock_generate):
        with patch("app.routers.claim_comparison.run_claim_comparison"):
            r = client.post(
                f"/api/files/{file.id}/claim-comparisons",
                json={
                    "claim_text": "Bir görüntü işleme sistemi olup, bir görüntü yakalama birimi ve bir işleme birimi içeren bir sistem.",
                    "claim_label": "İstem 1",
                    "prior_art_document_id": str(doc.id),
                },
                headers=headers,
            )

        assert r.status_code == 201
        comparison_id = r.json()["id"]

        # Run the task directly
        from app.tasks import run_claim_comparison
        run_claim_comparison.func(
            comparison_id=str(comparison_id),
            firm_id=str(firm.id),
        )

    # Verify the snippet was stripped
    session = Session(admin_engine, expire_on_commit=False)
    session.execute(
        text("SELECT set_config('app.firm_id', :fid, true)"),
        {"fid": str(firm.id)},
    )
    elements = (
        session.query(ClaimComparisonElement)
        .filter_by(comparison_id=comparison_id)
        .all()
    )
    session.close()

    assert len(elements) == 1
    # Hallucinated snippet should be stripped to None
    assert elements[0].source_snippet is None
    # Verdict should be downgraded from "found" to "partial"
    assert elements[0].verdict == "partial"
    assert elements[0].confidence == "low"


def test_element_not_found_no_snippet(admin_engine, client):
    """When LLM returns not_found, source_snippet is null."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    decomp = _mock_decomp_response([
        {"text": "Yapay zeka modülü", "order": 1},
    ])
    compare = _mock_compare_response([
        {
            "order": 1,
            "verdict": "not_found",
            "confidence": "low",
            "source_snippet": None,
            "reasoning": "Önceki sanatta bulunamadı",
            "argument_opportunity": "Bu eleman önceki sanatta yok",
        },
    ])

    responses = [decomp, compare]

    def mock_generate(prompt, **kwargs):
        return (responses.pop(0), 100)

    with patch("app.tasks.generate", new_callable=AsyncMock, side_effect=mock_generate):
        with patch("app.routers.claim_comparison.run_claim_comparison"):
            r = client.post(
                f"/api/files/{file.id}/claim-comparisons",
                json={
                    "claim_text": "Bir görüntü işleme sistemi olup, bir yapay zeka modülü içeren bir sistem.",
                    "claim_label": "İstem 1",
                    "prior_art_document_id": str(doc.id),
                },
                headers=headers,
            )

        assert r.status_code == 201
        comparison_id = r.json()["id"]

        from app.tasks import run_claim_comparison
        run_claim_comparison.func(
            comparison_id=str(comparison_id),
            firm_id=str(firm.id),
        )

    session = Session(admin_engine, expire_on_commit=False)
    session.execute(
        text("SELECT set_config('app.firm_id', :fid, true)"),
        {"fid": str(firm.id)},
    )
    elements = (
        session.query(ClaimComparisonElement)
        .filter_by(comparison_id=comparison_id)
        .all()
    )
    session.close()

    assert len(elements) == 1
    assert elements[0].verdict == "not_found"
    assert elements[0].source_snippet is None


# --- Notes update ---


def test_patch_notes(admin_engine, client):
    """PATCH updates notes on an element and creates an audit event."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)
    comparison = _seed_completed_comparison(
        admin_engine, firm.id, staff.id, file.id, doc.id
    )

    # Get the element id
    r = client.get(
        f"/api/claim-comparisons/{comparison.id}",
        headers=headers,
    )
    element_id = r.json()["elements"][0]["id"]

    # Patch notes
    r = client.patch(
        f"/api/claim-comparison-elements/{element_id}",
        json={"notes": "Bu eleman için argüman hazırlanıyor"},
        headers=headers,
    )
    assert r.status_code == 200
    assert r.json()["notes"] == "Bu eleman için argüman hazırlanıyor"

    # Verify audit event
    session = Session(admin_engine)
    audit = (
        session.query(AuditEvent)
        .filter_by(action="claim_comparison.element.notes")
        .first()
    )
    assert audit is not None
    session.close()


# --- RLS isolation ---


def test_rls_isolation(admin_engine, client):
    """Firm A cannot see Firm B's comparisons."""
    firm_a, staff_a, file_a, doc_a = _seed(admin_engine, "Firm A")
    firm_b, staff_b, file_b, doc_b = _seed(admin_engine, "Firm B")
    headers_a = auth_headers(staff_a, firm_a)
    headers_b = auth_headers(staff_b, firm_b)

    comparison = _seed_completed_comparison(
        admin_engine, firm_a.id, staff_a.id, file_a.id, doc_a.id
    )

    # Positive control: without this, an endpoint that 404s for everyone
    # would pass the isolation assertion below.
    r = client.get(
        f"/api/claim-comparisons/{comparison.id}",
        headers=headers_a,
    )
    assert r.status_code == 200

    # Firm B cannot see Firm A's comparison
    r = client.get(
        f"/api/claim-comparisons/{comparison.id}",
        headers=headers_b,
    )
    assert r.status_code == 404


# --- Auth gating ---


def test_client_role_forbidden(admin_engine, client):
    """Client-role user gets 403."""
    from tests.integration.conftest import seed_client_user

    firm, staff, file, doc = _seed(admin_engine)
    client_user = seed_client_user(admin_engine, firm.id)
    headers = auth_headers(client_user, firm)

    r = client.post(
        f"/api/files/{file.id}/claim-comparisons",
        json={
            "claim_text": "Bir görüntü işleme sistemi olup, bir görüntü yakalama birimi ve bir işleme birimi içeren bir sistem.",
            "claim_label": "İstem 1",
            "prior_art_document_id": str(doc.id),
        },
        headers=headers,
    )
    assert r.status_code == 403


# --- Audit events ---


def test_audit_event_on_create(admin_engine, client):
    """Creating a comparison records a claim_comparison.create audit event."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    with patch("app.routers.claim_comparison.run_claim_comparison"):
        client.post(
            f"/api/files/{file.id}/claim-comparisons",
            json={
                "claim_text": "Bir görüntü işleme sistemi olup, bir görüntü yakalama birimi ve bir işleme birimi içeren bir sistem.",
                "claim_label": "İstem 1",
                "prior_art_document_id": str(doc.id),
            },
            headers=headers,
        )

    session = Session(admin_engine)
    audit = (
        session.query(AuditEvent)
        .filter_by(action="claim_comparison.create")
        .first()
    )
    assert audit is not None
    session.close()


# --- Malformed LLM response ---


def test_malformed_llm_response_sets_failed(admin_engine, client):
    """Malformed LLM response sets status='failed' with error_message."""
    firm, staff, file, doc = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    # LLM returns invalid JSON for decomposition
    with patch("app.tasks.generate", new_callable=AsyncMock, return_value=("NOT JSON", 100)):
        with patch("app.routers.claim_comparison.run_claim_comparison"):
            r = client.post(
                f"/api/files/{file.id}/claim-comparisons",
                json={
                    "claim_text": "Bir görüntü işleme sistemi olup, bir görüntü yakalama birimi ve bir işleme birimi içeren bir sistem.",
                    "claim_label": "İstem 1",
                    "prior_art_document_id": str(doc.id),
                },
                headers=headers,
            )

            assert r.status_code == 201
            comparison_id = r.json()["id"]

        from app.tasks import run_claim_comparison
        run_claim_comparison.func(
            comparison_id=str(comparison_id),
            firm_id=str(firm.id),
        )

    session = Session(admin_engine, expire_on_commit=False)
    session.execute(
        text("SELECT set_config('app.firm_id', :fid, true)"),
        {"fid": str(firm.id)},
    )
    comparison = session.query(ClaimComparison).filter_by(id=comparison_id).first()
    session.close()

    assert comparison.status == "failed"
    assert comparison.error_message is not None
