"""Review queue, approve, and rule-derived override (spec 023 / ADR-005).

Integration tests against a disposable Postgres — same pattern as
test_deadlines_endpoint.py (spec 009). The RLS scoping matters here too:
the review queue deliberately carries no ``firm_id`` clause, so a test that
seeded a single firm would pass whether or not the policy applied.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import AuditEvent, Deadline, DeadlineRuleConfig, Firm, PatentFile, User
from app.security import create_access_token, hash_password
from tests.conftest import requires_disposable_db, wipe_all

pytestmark = requires_disposable_db

# The app computes "today" server-side (datetime.now(UTC).date()), so the
# tests must anchor to the real current date — a hardcoded date goes stale
# the day after it's written and every seeded deadline silently shifts.
TODAY = datetime.now(UTC).date()




@pytest.fixture(autouse=True)
def _clean_db(admin_engine):
    wipe_all(admin_engine)
    yield
    wipe_all(admin_engine)
def _seed_firm(session, firm_name, email, deadlines_data):
    """One firm, one user, one file, and its deadlines.
    `deadlines_data` is a list of dicts with keys: deadline_type, due_date,
    status, rule_id (optional), basis_date (optional), offset_days (optional),
    confidence (optional)."""
    firm = Firm(name=firm_name)
    session.add(firm)
    session.flush()

    user = User(firm_id=firm.id, email=email, password_hash=hash_password("test123456"))
    session.add(user)

    file = PatentFile(
        firm_id=firm.id,
        application_no=f"2024/{firm_name[-1]}0001",
        title=f"{firm_name} dosyası",
    )
    session.add(file)
    session.flush()

    for d in deadlines_data:
        session.add(
            Deadline(
                id=uuid.uuid4(),
                firm_id=firm.id,
                file_id=file.id,
                deadline_type=d["deadline_type"],
                due_date=d["due_date"],
                status=d["status"],
                rule_id=d.get("rule_id"),
                basis_date=d.get("basis_date"),
                offset_days=d.get("offset_days"),
                confidence=d.get("confidence"),
            )
        )
    return firm, user, file


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


# --- Review queue ---


def test_review_queue_returns_only_needs_review(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, _ = _seed_firm(
        session, "Firm A", "a@test.com",
        [
            {"deadline_type": "itiraz", "due_date": TODAY + timedelta(days=10),
             "status": "needs_review", "rule_id": "itiraz", "confidence": "low"},
            {"deadline_type": "cevap", "due_date": TODAY + timedelta(days=5),
             "status": "pending"},
        ],
    )
    session.commit()
    session.close()

    response = client.get("/deadlines/review", headers=_auth(user, firm))
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body) == 1
    assert body[0]["deadline_type"] == "itiraz"
    assert body[0]["status"] == "needs_review"
    assert body[0]["rule_id"] == "itiraz"
    assert body[0]["confidence"] == "low"
    assert body[0]["rule_description_tr"] is not None


def test_review_queue_denied_for_client(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm, _, file = _seed_firm(
        session, "Firm B", "b@test.com",
        [{"deadline_type": "itiraz", "due_date": TODAY, "status": "needs_review"}],
    )
    client_user = User(
        firm_id=firm.id, email="client@b.com",
        password_hash=hash_password("test123456"), role="client",
    )
    session.add(client_user)
    session.flush()
    file.client_user_id = client_user.id
    session.commit()
    session.close()

    headers = {"Authorization": f"Bearer {create_access_token(user_id=client_user.id, firm_id=firm.id)}"}
    response = client.get("/deadlines/review", headers=headers)
    assert response.status_code == 403


def test_review_queue_scoped_to_firm(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm_a, user_a, _ = _seed_firm(
        session, "Firm C", "c@test.com",
        [{"deadline_type": "itiraz", "due_date": TODAY, "status": "needs_review"}],
    )
    _seed_firm(
        session, "Firm D", "d@test.com",
        [{"deadline_type": "cevap", "due_date": TODAY, "status": "needs_review"}],
    )
    session.commit()
    session.close()

    response = client.get("/deadlines/review", headers=_auth(user_a, firm_a))
    body = response.json()
    assert len(body) == 1
    assert body[0]["deadline_type"] == "itiraz"
    assert "cevap" not in response.text


def test_review_queue_uses_firm_scoped_rule_description(client, admin_engine):
    """A firm-created custom rule (not in the hardcoded RULES list) is
    looked up via get_rule_for_firm, so its description_tr appears in the
    review queue. Regression for the get_rule_by_id bug (spec 029)."""
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file = _seed_firm(
        session, "Firm K", "k@test.com",
        [{"deadline_type": "yenileme", "due_date": TODAY + timedelta(days=30),
          "status": "needs_review", "rule_id": "yenileme", "confidence": "low"}],
    )
    # Seed a custom rule that is NOT in the hardcoded RULES list.
    session.add(
        DeadlineRuleConfig(
            id=uuid.uuid4(),
            firm_id=firm.id,
            rule_id="yenileme",
            action_keyword="yenileme",
            offset_days=365,
            basis="filing_date",
            legal_source=None,
            description_tr="Yenileme süresi (1 yıl)",
            is_active=True,
        )
    )
    session.commit()
    session.close()

    response = client.get("/deadlines/review", headers=_auth(user, firm))
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body) == 1
    assert body[0]["rule_id"] == "yenileme"
    # Before the fix this was null — get_rule_by_id("yenileme") returned
    # None because "yenileme" is not in the hardcoded RULES list.
    assert body[0]["rule_description_tr"] == "Yenileme süresi (1 yıl)"


# --- Approve ---


def test_approve_moves_needs_review_to_pending(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file = _seed_firm(
        session, "Firm E", "e@test.com",
        [{"deadline_type": "itiraz", "due_date": TODAY + timedelta(days=30),
          "status": "needs_review", "rule_id": "itiraz", "confidence": "low"}],
    )
    session.commit()
    session.close()

    # Get the deadline ID from the review queue.
    review = client.get("/deadlines/review", headers=_auth(user, firm)).json()
    deadline_id = review[0]["id"]

    response = client.post(
        f"/deadlines/{deadline_id}/approve",
        json={},
        headers=_auth(user, firm),
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "pending"

    # Verify an audit event was recorded.
    session = Session(admin_engine)
    audit = session.query(AuditEvent).filter_by(action="deadline.approve").first()
    assert audit is not None
    session.close()


def test_approve_with_date_override_saves_previous(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file = _seed_firm(
        session, "Firm F", "f@test.com",
        [{"deadline_type": "itiraz", "due_date": TODAY + timedelta(days=30),
          "status": "needs_review", "rule_id": "itiraz", "confidence": "low"}],
    )
    session.commit()
    session.close()

    review = client.get("/deadlines/review", headers=_auth(user, firm)).json()
    deadline_id = review[0]["id"]
    original_date = review[0]["due_date"]
    new_date = (TODAY + timedelta(days=60)).isoformat()

    response = client.post(
        f"/deadlines/{deadline_id}/approve",
        json={"due_date": new_date},
        headers=_auth(user, firm),
    )
    assert response.status_code == 200
    assert response.json()["due_date"] == new_date

    # Verify previous_due_date was saved and audit has both dates.
    session = Session(admin_engine)
    deadline = session.get(Deadline, uuid.UUID(deadline_id))
    assert str(deadline.previous_due_date) == original_date
    audit = session.query(AuditEvent).filter_by(action="deadline.approve").first()
    assert audit.payload["previous_due_date"] == original_date
    assert audit.payload["new_due_date"] == new_date
    session.close()


def test_approve_rejects_non_review_deadline(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file = _seed_firm(
        session, "Firm G", "g@test.com",
        [{"deadline_type": "cevap", "due_date": TODAY + timedelta(days=10),
          "status": "pending"}],
    )
    session.commit()
    session.close()

    body = client.get("/deadlines", headers=_auth(user, firm)).json()
    deadline_id = body[0]["id"]

    response = client.post(
        f"/deadlines/{deadline_id}/approve",
        json={},
        headers=_auth(user, firm),
    )
    assert response.status_code == 409


# --- Override with reason ---


def test_override_requires_reason_for_rule_derived(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file = _seed_firm(
        session, "Firm H", "h@test.com",
        [{"deadline_type": "itiraz", "due_date": TODAY + timedelta(days=30),
          "status": "pending", "rule_id": "itiraz", "confidence": "low"}],
    )
    session.commit()
    session.close()

    body = client.get("/deadlines", headers=_auth(user, firm)).json()
    deadline_id = body[0]["id"]

    response = client.patch(
        f"/deadlines/{deadline_id}",
        json={"due_date": (TODAY + timedelta(days=60)).isoformat()},
        headers=_auth(user, firm),
    )
    assert response.status_code == 422


def test_override_with_reason_saves_previous_and_audits(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file = _seed_firm(
        session, "Firm I", "i@test.com",
        [{"deadline_type": "itiraz", "due_date": TODAY + timedelta(days=30),
          "status": "pending", "rule_id": "itiraz", "confidence": "low"}],
    )
    session.commit()
    session.close()

    body = client.get("/deadlines", headers=_auth(user, firm)).json()
    deadline_id = body[0]["id"]
    original_date = body[0]["due_date"]
    new_date = (TODAY + timedelta(days=60)).isoformat()

    response = client.patch(
        f"/deadlines/{deadline_id}",
        json={"due_date": new_date, "reason": "Müvekkil ek süre talebi"},
        headers=_auth(user, firm),
    )
    assert response.status_code == 200
    assert response.json()["due_date"] == new_date

    session = Session(admin_engine)
    deadline = session.get(Deadline, uuid.UUID(deadline_id))
    assert str(deadline.previous_due_date) == original_date
    audit = session.query(AuditEvent).filter_by(action="deadline.override").first()
    assert audit is not None
    assert audit.payload["reason"] == "Müvekkil ek süre talebi"
    session.close()


def test_manual_deadline_override_does_not_require_reason(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file = _seed_firm(
        session, "Firm J", "j@test.com",
        [{"deadline_type": "genel", "due_date": TODAY + timedelta(days=10),
          "status": "pending"}],  # rule_id = NULL (manual)
    )
    session.commit()
    session.close()

    body = client.get("/deadlines", headers=_auth(user, firm)).json()
    deadline_id = body[0]["id"]

    response = client.patch(
        f"/deadlines/{deadline_id}",
        json={"due_date": (TODAY + timedelta(days=20)).isoformat()},
        headers=_auth(user, firm),
    )
    assert response.status_code == 200
    # Audit action should be deadline.update, not deadline.override.
    session = Session(admin_engine)
    audit = session.query(AuditEvent).filter_by(action="deadline.override").first()
    assert audit is None
    update_audit = session.query(AuditEvent).filter_by(action="deadline.update").first()
    assert update_audit is not None
    session.close()
