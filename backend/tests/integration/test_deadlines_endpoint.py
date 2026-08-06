"""GET /deadlines: cross-firm isolation and filters (spec 009).

The isolation assertion matters more than the filters. This endpoint joins
two tenant-scoped tables and deliberately carries no `firm_id` clause of its
own -- RLS is the only thing standing between firm A and firm B's deadline
list (ADR-0004). A test that seeded a single firm would pass whether or not
the policy applied.
"""

import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import Deadline, Firm, PatentFile, User
from app.security import create_access_token, hash_password
from tests.conftest import TABLES_IN_DELETE_ORDER, requires_disposable_db

pytestmark = requires_disposable_db

TODAY = date(2026, 8, 6)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_engine():
    return create_engine(settings.migration_database_url, pool_pre_ping=True)


@pytest.fixture(autouse=True)
def _clean_db(admin_engine):
    def wipe():
        with admin_engine.begin() as conn:
            for table in TABLES_IN_DELETE_ORDER:
                conn.execute(text(f"DELETE FROM {table}"))

    wipe()
    yield
    wipe()


def _seed_firm(session, firm_name, email, deadlines):
    """One firm, one user, one file, and its deadlines.
    `deadlines` is a list of (deadline_type, due_date, status)."""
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

    for deadline_type, due_date, status in deadlines:
        session.add(
            Deadline(
                id=uuid.uuid4(),
                firm_id=firm.id,
                file_id=file.id,
                deadline_type=deadline_type,
                due_date=due_date,
                status=status,
            )
        )
    return firm, user, file


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


def test_deadlines_are_scoped_to_the_callers_firm(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm_a, user_a, _ = _seed_firm(
        session, "Firm A", "a@test.com", [("itiraz", TODAY - timedelta(days=3), "pending")]
    )
    _seed_firm(
        session, "Firm B", "b@test.com", [("cevap", TODAY + timedelta(days=5), "pending")]
    )
    session.commit()
    session.close()

    response = client.get("/deadlines", headers=_auth(user_a, firm_a))
    assert response.status_code == 200, response.text
    body = response.json()

    assert len(body) == 1
    assert body[0]["deadline_type"] == "itiraz"
    # Firm B's deadline type must not appear anywhere in the payload.
    assert "cevap" not in response.text


def test_rows_carry_file_context(client, admin_engine):
    """The point of the join: a list row renders without a second request."""
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file = _seed_firm(
        session, "Firm C", "c@test.com", [("itiraz", TODAY, "pending")]
    )
    session.commit()
    session.close()

    body = client.get("/deadlines", headers=_auth(user, firm)).json()
    assert body[0]["application_no"] == "2024/C0001"
    assert body[0]["file_title"] == "Firm C dosyası"
    assert body[0]["file_id"] == str(file.id)


def test_ordered_soonest_first(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, _ = _seed_firm(
        session,
        "Firm D",
        "d@test.com",
        [
            ("gec", TODAY + timedelta(days=30), "pending"),
            ("acil", TODAY - timedelta(days=2), "pending"),
            ("yakin", TODAY + timedelta(days=3), "pending"),
        ],
    )
    session.commit()
    session.close()

    body = client.get("/deadlines", headers=_auth(user, firm)).json()
    assert [d["deadline_type"] for d in body] == ["acil", "yakin", "gec"]


def test_status_and_due_before_filters(client, admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm, user, _ = _seed_firm(
        session,
        "Firm E",
        "e@test.com",
        [
            ("bitti", TODAY - timedelta(days=10), "completed"),
            ("acik", TODAY + timedelta(days=2), "pending"),
            ("uzak", TODAY + timedelta(days=90), "pending"),
        ],
    )
    session.commit()
    session.close()
    headers = _auth(user, firm)

    pending = client.get("/deadlines?status=pending", headers=headers).json()
    assert {d["deadline_type"] for d in pending} == {"acik", "uzak"}

    soon = client.get(
        f"/deadlines?due_before={(TODAY + timedelta(days=7)).isoformat()}", headers=headers
    ).json()
    assert {d["deadline_type"] for d in soon} == {"bitti", "acik"}
