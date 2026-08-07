"""IP type field integration tests (spec 024 / ADR-0008).

Tests the full stack: create file with ip_type, filter by ip_type, update
ip_type, CSV import with ip_type, and ETEBS _find_or_create_file mapping.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import Firm, PatentFile, User
from app.security import create_access_token, hash_password
from tests.conftest import requires_disposable_db

pytestmark = requires_disposable_db


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_engine():
    engine = create_engine(settings.migration_database_url, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def _clean_db(admin_engine):
    def wipe():
        with admin_engine.begin() as conn:
            # Disable FK checks during the wipe — the app's connection pool
            # can commit an audit_event between DELETE FROM audit_events and
            # DELETE FROM users, causing a ForeignKeyViolation. With
            # session_replication_role='replica', FK triggers are skipped.
            conn.execute(text("SET session_replication_role = 'replica'"))
            for table in (
                "audit_events", "emails", "user_feedback", "ai_drafts",
                "deadlines", "documents", "patent_files", "users", "firms",
            ):
                conn.execute(text(f"DELETE FROM {table}"))
            conn.execute(text("SET session_replication_role = 'origin'"))

    wipe()
    yield
    wipe()


def _seed(admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name="Test Firm")
    session.add(firm)
    session.flush()
    staff = User(
        firm_id=firm.id, email="staff@test.com", password_hash=hash_password("test123456")
    )
    session.add(staff)
    session.commit()
    session.close()
    return firm, staff


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


def test_create_file_with_ip_type(client, admin_engine):
    firm, staff = _seed(admin_engine)
    resp = client.post(
        "/files",
        headers=_auth(staff, firm),
        json={"application_no": "2024/0001", "title": "Test", "ip_type": "trademark"},
    )
    assert resp.status_code == 201
    assert resp.json()["ip_type"] == "trademark"


def test_create_file_without_ip_type(client, admin_engine):
    firm, staff = _seed(admin_engine)
    resp = client.post(
        "/files",
        headers=_auth(staff, firm),
        json={"application_no": "2024/0002", "title": "Test"},
    )
    assert resp.status_code == 201
    assert resp.json()["ip_type"] is None


def test_filter_by_ip_type(client, admin_engine):
    firm, staff = _seed(admin_engine)
    # Create two files with different ip_types
    client.post("/files", headers=_auth(staff, firm),
                json={"application_no": "2024/T1", "title": "T1", "ip_type": "trademark"})
    client.post("/files", headers=_auth(staff, firm),
                json={"application_no": "2024/P1", "title": "P1", "ip_type": "patent"})

    # Filter for trademarks only
    resp = client.get("/files?ip_type=trademark", headers=_auth(staff, firm))
    assert resp.status_code == 200
    files = resp.json()
    assert len(files) == 1
    assert files[0]["ip_type"] == "trademark"

    # Filter for patents only
    resp = client.get("/files?ip_type=patent", headers=_auth(staff, firm))
    assert len(resp.json()) == 1
    assert resp.json()[0]["ip_type"] == "patent"

    # No filter → both
    resp = client.get("/files", headers=_auth(staff, firm))
    assert len(resp.json()) == 2


def test_update_ip_type(client, admin_engine):
    firm, staff = _seed(admin_engine)
    create = client.post(
        "/files",
        headers=_auth(staff, firm),
        json={"application_no": "2024/0003", "title": "Test"},
    )
    file_id = create.json()["id"]

    resp = client.patch(
        f"/files/{file_id}",
        headers=_auth(staff, firm),
        json={"ip_type": "design"},
    )
    assert resp.status_code == 200
    assert resp.json()["ip_type"] == "design"


def test_file_detail_includes_ip_type(client, admin_engine):
    firm, staff = _seed(admin_engine)
    create = client.post(
        "/files",
        headers=_auth(staff, firm),
        json={"application_no": "2024/0004", "title": "Test", "ip_type": "design"},
    )
    file_id = create.json()["id"]

    resp = client.get(f"/files/{file_id}", headers=_auth(staff, firm))
    assert resp.status_code == 200
    assert resp.json()["ip_type"] == "design"


def test_csv_import_with_ip_type(client, admin_engine):
    firm, staff = _seed(admin_engine)
    csv_content = (
        b"application_no,title,ip_type\n"
        b"2024/C1,Foo,trademark\n"
        b"2024/C2,Bar,patent\n"
    )
    # Preview
    resp = client.post(
        "/files/import",
        headers=_auth(staff, firm),
        files={"file": ("test.csv", csv_content, "text/csv")},
    )
    assert resp.status_code == 200
    preview = resp.json()
    assert preview["valid_rows"] == 2
    assert preview["rows"][0]["ip_type"] == "trademark"

    # Confirm
    resp = client.post(
        "/files/import/confirm",
        headers=_auth(staff, firm),
        files={"file": ("test.csv", csv_content, "text/csv")},
        data={"session_token": preview["session_token"]},
    )
    assert resp.status_code == 201
    result = resp.json()
    assert result["created"] == 2

    # Verify the files were created with ip_type
    resp = client.get("/files?ip_type=trademark", headers=_auth(staff, firm))
    assert len(resp.json()) == 1


def test_csv_import_without_ip_type(client, admin_engine):
    """CSV without ip_type column imports fine, ip_type stays null."""
    firm, staff = _seed(admin_engine)
    csv_content = b"application_no,title\n2024/C3,Foo\n"

    resp = client.post(
        "/files/import",
        headers=_auth(staff, firm),
        files={"file": ("test.csv", csv_content, "text/csv")},
    )
    assert resp.status_code == 200
    assert resp.json()["valid_rows"] == 1

    # Confirm
    resp = client.post(
        "/files/import/confirm",
        headers=_auth(staff, firm),
        files={"file": ("test.csv", csv_content, "text/csv")},
        data={"session_token": resp.json()["session_token"]},
    )
    assert resp.status_code == 201

    # Verify ip_type is null
    resp = client.get("/files", headers=_auth(staff, firm))
    files = resp.json()
    assert len(files) == 1
    assert files[0]["ip_type"] is None


def test_etebs_find_or_create_sets_ip_type(admin_engine):
    """ETEBS _find_or_create_file sets ip_type on new matters."""
    from app.tasks import _find_or_create_file

    session = Session(admin_engine, expire_on_commit=False)
    try:
        firm = Firm(name="ETEBS Test")
        session.add(firm)
        session.flush()
        # SET LOCAL doesn't accept bind parameters in psycopg — use a literal.
        session.execute(text(f"SET LOCAL app.firm_id = '{firm.id}'"))

        file = _find_or_create_file(session, firm.id, "2026/030966", "trademark")
        assert file.ip_type == "trademark"
    finally:
        session.rollback()
        session.close()


def test_etebs_find_or_create_does_not_overwrite_ip_type(admin_engine):
    """Existing matters keep their ip_type — ETEBS doesn't overwrite."""
    from app.tasks import _find_or_create_file

    session = Session(admin_engine, expire_on_commit=False)
    try:
        firm = Firm(name="ETEBS Test 2")
        session.add(firm)
        session.flush()
        session.execute(text(f"SET LOCAL app.firm_id = '{firm.id}'"))

        # Create a file with ip_type=patent
        existing = PatentFile(
            firm_id=firm.id, application_no="2026/099999", title="Existing", ip_type="patent"
        )
        session.add(existing)
        session.flush()

        # ETEBS tries to create with trademark — should return existing, not overwrite
        file = _find_or_create_file(session, firm.id, "2026/099999", "trademark")
        assert file.id == existing.id
        assert file.ip_type == "patent"  # NOT overwritten
    finally:
        session.rollback()
        session.close()
