"""Integration tests for prior-art search assistant (spec 033).

Tests search creation (async), listing, retrieval with results, result
review updates, RLS isolation, auth gating, and corpus stats. All
external calls (BigQuery, OpenRouter embeddings, OpenRouter LLM) are
mocked — no real external calls in the test suite.
"""

import uuid
from datetime import UTC, date, datetime
from unittest.mock import patch

from sqlalchemy.orm import Session

from app.models import AuditEvent, PatentCorpus, PriorArtResult, PriorArtSearch
from tests.conftest import requires_disposable_db
from tests.integration.conftest import (
    auth_headers,
    seed_client_user,
    seed_file,
    seed_firm,
)

pytestmark = requires_disposable_db


def _seed(admin_engine, firm_name="Test Firm"):
    firm, staff = seed_firm(admin_engine, firm_name)
    file = seed_file(
        admin_engine,
        firm.id,
        "2020/12345",
        filing_date=date(2020, 6, 15),
        title="Test Patent",
    )
    return firm, staff, file


def _seed_corpus(admin_engine, count=5):
    """Seed patent_corpus with test rows (with dummy embeddings).
    Returns list of corpus IDs."""
    session = Session(admin_engine, expire_on_commit=False)
    ids = []
    for i in range(count):
        row = PatentCorpus(
            publication_number=f"TR-2018-{i:05d}-A",
            country="TR",
            doc_number=f"2018/{i:05d}",
            kind="A",
            title=f"Turkish patent about method {i} for processing data",
            abstract=f"An apparatus and method for processing data using technique {i}.",
            applicants=[f"Applicant {i}"],
            inventors=[f"Inventor {i}"],
            ipc_classes=[f"G06F{i}/00"],
            cpc_classes=[],
            filing_date=date(2018, 1, 1 + i),
            publication_date=date(2019, 1, 1 + i),
            priority_date=date(2018, 1, 1 + i),
            family_id=f"FAM{i}",
            embedding=[0.1 * i] * 1024,
            embedded_at=datetime(2026, 8, 9, 12, 0, 0, tzinfo=UTC),
        )
        session.add(row)
        session.flush()
        ids.append(row.id)
    session.commit()
    session.close()
    return ids


def _seed_completed_search(admin_engine, firm_id, staff_id, file_id=None, n_results=5):
    """Seed a completed prior_art_searches + prior_art_results."""
    session = Session(admin_engine, expire_on_commit=False)
    corpus_ids = _seed_corpus(admin_engine, n_results)

    # Re-fetch corpus rows in this session
    corpus_rows = session.query(PatentCorpus).filter(PatentCorpus.id.in_(corpus_ids)).all()

    search = PriorArtSearch(
        firm_id=firm_id,
        file_id=file_id,
        query_text="A method for processing data using advanced techniques " + "x" * 30,
        extracted_keywords=["method", "processing", "data"],
        extracted_classes=["G06F"],
        status="completed",
        result_count=n_results,
        novelty_risk="moderate",
        risk_summary="Benzer başvurular mevcut.",
        created_by=staff_id,
        completed_at=datetime(2026, 8, 9, 14, 0, 0, tzinfo=UTC),
    )
    session.add(search)
    session.flush()

    for i, cr in enumerate(corpus_rows):
        result = PriorArtResult(
            firm_id=firm_id,
            search_id=search.id,
            corpus_id=cr.id,
            similarity_score=0.9 - i * 0.1,
            title=cr.title,
            abstract=cr.abstract,
            applicants=cr.applicants,
            inventors=cr.inventors,
            ipc_classes=cr.ipc_classes,
            cpc_classes=cr.cpc_classes,
            filing_date=cr.filing_date,
            publication_date=cr.publication_date,
            priority_date=cr.priority_date,
            family_id=cr.family_id,
            url=f"https://worldwide.espacenet.com/patent/search?q={cr.publication_number}",
            rank=i + 1,
        )
        session.add(result)

    session.commit()
    session.close()
    return search


# --- Search creation ---


def test_create_search_returns_pending(admin_engine, client):
    """POST creates a search with status='pending' and returns 201."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    with patch("app.routers.prior_art.run_prior_art_search") as mock_task:
        r = client.post(
            "/api/prior-art/searches",
            json={
                "query_text": "A novel method for processing semiconductor wafers using plasma etching technology.",
                "file_id": str(file.id),
            },
            headers=headers,
        )
    assert r.status_code == 201
    data = r.json()
    assert data["status"] == "pending"
    assert data["result_count"] == 0
    assert data["results"] == []
    mock_task.defer.assert_called_once()


def test_create_search_short_query_422(admin_engine, client):
    """query_text < 50 chars returns 422."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    r = client.post(
        "/api/prior-art/searches",
        json={"query_text": "too short", "file_id": str(file.id)},
        headers=headers,
    )
    assert r.status_code == 422


def test_create_search_creates_audit_event(admin_engine, client):
    """Creating a search records a prior_art.search.create audit event."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    with patch("app.routers.prior_art.run_prior_art_search"):
        client.post(
            "/api/prior-art/searches",
            json={
                "query_text": "A novel method for processing semiconductor wafers using plasma etching technology.",
                "file_id": str(file.id),
            },
            headers=headers,
        )

    session = Session(admin_engine)
    audit = session.query(AuditEvent).filter_by(action="prior_art.search.create").first()
    assert audit is not None
    assert audit.firm_id == firm.id
    session.close()


# --- Listing ---


def test_list_searches_by_file(admin_engine, client):
    """GET returns searches for the firm, filtered by file_id."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)
    _seed_completed_search(admin_engine, firm.id, staff.id, file.id)

    r = client.get(
        f"/api/prior-art/searches?file_id={file.id}",
        headers=headers,
    )
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["status"] == "completed"
    assert data[0]["result_count"] == 5


def test_list_searches_empty(admin_engine, client):
    """GET with no searches returns empty list."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    r = client.get("/api/prior-art/searches", headers=headers)
    assert r.status_code == 200
    assert r.json() == []


# --- Get search with results ---


def test_get_search_with_results(admin_engine, client):
    """GET /{id} returns the search with results sorted by rank."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)
    search = _seed_completed_search(admin_engine, firm.id, staff.id, file.id)

    r = client.get(
        f"/api/prior-art/searches/{search.id}",
        headers=headers,
    )
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "completed"
    assert data["novelty_risk"] == "moderate"
    assert len(data["results"]) == 5
    assert data["results"][0]["rank"] == 1
    assert data["results"][0]["similarity_score"] > data["results"][1]["similarity_score"]


def test_get_search_not_found(admin_engine, client):
    """GET with unknown id returns 404."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)

    r = client.get(
        f"/api/prior-art/searches/{uuid.uuid4()}",
        headers=headers,
    )
    assert r.status_code == 404


# --- Result review ---


def test_update_result_sets_reviewed(admin_engine, client):
    """PATCH sets relevant, notes, reviewed=True, and creates audit event."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)
    search = _seed_completed_search(admin_engine, firm.id, staff.id, file.id)

    session = Session(admin_engine, expire_on_commit=False)
    result = session.query(PriorArtResult).filter_by(search_id=search.id).first()
    result_id = result.id
    session.close()

    r = client.patch(
        f"/api/prior-art/results/{result_id}",
        json={"relevant": True, "notes": "İlgili önceki teknik"},
        headers=headers,
    )
    assert r.status_code == 200
    data = r.json()
    assert data["reviewed"] is True
    assert data["relevant"] is True
    assert data["notes"] == "İlgili önceki teknik"

    # Verify audit event
    session = Session(admin_engine)
    audit = session.query(AuditEvent).filter_by(action="prior_art.result.review").first()
    assert audit is not None
    session.close()


# --- RLS isolation ---


def test_rls_isolation(admin_engine, client):
    """Firm A's searches are not visible to Firm B."""
    firm_a, staff_a, file_a = _seed(admin_engine, "Firm A")
    firm_b, staff_b, file_b = _seed(admin_engine, "Firm B")
    headers_a = auth_headers(staff_a, firm_a)
    headers_b = auth_headers(staff_b, firm_b)

    search = _seed_completed_search(admin_engine, firm_a.id, staff_a.id, file_a.id)

    # Positive control: without this, an endpoint that 404s for everyone
    # would pass the isolation assertion below.
    r = client.get(
        f"/api/prior-art/searches/{search.id}",
        headers=headers_a,
    )
    assert r.status_code == 200

    # Firm B cannot see Firm A's search
    r = client.get(
        f"/api/prior-art/searches/{search.id}",
        headers=headers_b,
    )
    assert r.status_code == 404


# --- Auth gating ---


def test_non_staff_cannot_access(admin_engine, client):
    """Client token gets 403."""
    firm, staff, file = _seed(admin_engine)
    client_user = seed_client_user(admin_engine, firm.id)
    client_headers = auth_headers(client_user, firm)

    r = client.post(
        "/api/prior-art/searches",
        json={"query_text": "x" * 60},
        headers=client_headers,
    )
    assert r.status_code == 403


# --- Corpus stats ---


def test_corpus_stats(admin_engine, client):
    """GET /corpus-stats returns total and embedded counts."""
    firm, staff, file = _seed(admin_engine)
    headers = auth_headers(staff, firm)
    _seed_corpus(admin_engine, 5)

    r = client.get("/api/prior-art/corpus-stats", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["total_patents"] == 5
    assert data["embedded_count"] == 5
