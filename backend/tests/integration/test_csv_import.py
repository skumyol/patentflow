"""CSV import: preview/confirm, duplicates, race, RLS (spec 015).

The against-existing-files duplicate check and the inserts need the DB, so
they live here. The pure parser/validator is covered by tests/unit/
test_csv_import.py.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import Firm, PatentFile, User
from app.security import CLIENT_ROLE, create_access_token, hash_password
from tests.conftest import TABLES_IN_DELETE_ORDER, requires_disposable_db

pytestmark = requires_disposable_db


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


def _seed(admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm_a = Firm(name="Firm A")
    firm_b = Firm(name="Firm B")
    session.add_all([firm_a, firm_b])
    session.flush()
    staff_a = User(firm_id=firm_a.id, email="staff@a.com", password_hash=hash_password("test123456"))
    client_a = User(
        firm_id=firm_a.id, email="client@a.com", password_hash=hash_password("test123456"), role=CLIENT_ROLE
    )
    staff_b = User(firm_id=firm_b.id, email="staff@b.com", password_hash=hash_password("test123456"))
    session.add_all([staff_a, client_a, staff_b])
    session.commit()
    session.close()
    return firm_a, staff_a, client_a, firm_b, staff_b


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


def _csv_bytes(text: str) -> bytes:
    return text.encode("utf-8")


def _files_in_firm(admin_engine, firm_id):
    with Session(admin_engine) as s:
        return {
            r[0] for r in s.execute(
                text("SELECT application_no FROM patent_files WHERE firm_id = :fid"),
                {"fid": str(firm_id)},
            )
        }


def _audit_count(admin_engine):
    with Session(admin_engine) as s:
        return s.execute(text("SELECT count(*) FROM audit_events")).scalar_one()


def test_happy_path_creates_files(client, admin_engine):
    firm_a, staff_a, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    csv_data = "application_no,title,filing_date,applicant\n2024/0001,A,2026-01-15,V\n2024/0002,B,2026-02-20,W\n"

    preview = client.post(
        "/files/import",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
    ).json()
    assert preview["valid_rows"] == 2
    assert preview["invalid_rows"] == 0
    assert preview["duplicates"] == 0
    token = preview["session_token"]
    assert token

    result = client.post(
        "/files/import/confirm",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
        data={"session_token": token},
    ).json()
    assert result["created"] == 2
    assert _files_in_firm(admin_engine, firm_a.id) == {"2024/0001", "2024/0002"}


def test_duplicate_against_existing_flagged_and_skipped(client, admin_engine):
    firm_a, staff_a, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    # Seed an existing file.
    session = Session(admin_engine, expire_on_commit=False)
    session.add(PatentFile(firm_id=firm_a.id, application_no="2024/0001", title="exists"))
    session.commit()
    session.close()

    csv_data = "application_no,title\n2024/0001,dup\n2024/0002,new\n"
    preview = client.post(
        "/files/import",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
    ).json()
    assert preview["duplicates"] == 1
    # The duplicate row is invalid.
    dup_row = [r for r in preview["rows"] if r["application_no"] == "2024/0001"][0]
    assert not dup_row["valid"]

    result = client.post(
        "/files/import/confirm",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
        data={"session_token": preview["session_token"]},
    ).json()
    assert result["created"] == 1
    assert _files_in_firm(admin_engine, firm_a.id) == {"2024/0001", "2024/0002"}


def test_missing_application_no_column(client, admin_engine):
    firm_a, staff_a, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    preview = client.post(
        "/files/import",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes("title,filing_date\nA,2026-01-15\n"), "text/csv")},
    ).json()
    assert preview["valid_rows"] == 0
    assert preview["error"] is not None
    assert "application_no" in preview["error"]


def test_invalid_rows_skipped_valid_rows_created(client, admin_engine):
    firm_a, staff_a, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    csv_data = "application_no,filing_date\n2024/0001,12/03/2026\n2024/0002,2026-02-20\n"
    preview = client.post(
        "/files/import",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
    ).json()
    assert preview["valid_rows"] == 1
    assert preview["invalid_rows"] == 1

    result = client.post(
        "/files/import/confirm",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
        data={"session_token": preview["session_token"]},
    ).json()
    assert result["created"] == 1
    assert _files_in_firm(admin_engine, firm_a.id) == {"2024/0002"}


def test_confirm_rejects_edited_file(client, admin_engine):
    """A file changed between preview and confirm must not import -- the hash
    in the token no longer matches."""
    firm_a, staff_a, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    original = "application_no,title\n2024/0001,A\n"
    edited = "application_no,title\n2024/0001,CHANGED\n2024/0002,B\n"
    preview = client.post(
        "/files/import",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(original), "text/csv")},
    ).json()

    resp = client.post(
        "/files/import/confirm",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(edited), "text/csv")},
        data={"session_token": preview["session_token"]},
    )
    assert resp.status_code == 409
    assert _files_in_firm(admin_engine, firm_a.id) == set()


def test_expired_token_rejected(client, admin_engine):
    firm_a, staff_a, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    csv_data = "application_no,title\n2024/0001,A\n"
    resp = client.post(
        "/files/import/confirm",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
        data={"session_token": "invalid.token.here"},
    )
    assert resp.status_code == 401
    assert _files_in_firm(admin_engine, firm_a.id) == set()


def test_race_between_preview_and_confirm(client, admin_engine):
    """A file created between preview and confirm with a conflicting number is
    skipped at confirm (re-checked), so `created` reflects only real inserts."""
    firm_a, staff_a, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    csv_data = "application_no,title\n2024/0001,A\n2024/0002,B\n"
    preview = client.post(
        "/files/import",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
    ).json()

    # Create 2024/0001 directly between preview and confirm.
    session = Session(admin_engine, expire_on_commit=False)
    session.add(PatentFile(firm_id=firm_a.id, application_no="2024/0001", title="raced"))
    session.commit()
    session.close()

    result = client.post(
        "/files/import/confirm",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
        data={"session_token": preview["session_token"]},
    ).json()
    assert result["created"] == 1


def test_client_forbidden(client, admin_engine):
    firm_a, _, client_a, _, _ = _seed(admin_engine)
    headers = _auth(client_a, firm_a)
    csv_data = "application_no,title\n2024/0001,A\n"
    resp = client.post(
        "/files/import",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
    )
    assert resp.status_code == 403


def test_cross_firm_duplicate_not_flagged(client, admin_engine):
    """Firm B has a file with number X; firm A importing X is NOT a duplicate
    (RLS hides firm B) and imports successfully."""
    firm_a, staff_a, _, firm_b, staff_b = _seed(admin_engine)
    # Firm B has 2024/0001.
    session = Session(admin_engine, expire_on_commit=False)
    session.add(PatentFile(firm_id=firm_b.id, application_no="2024/0001", title="b"))
    session.commit()
    session.close()

    csv_data = "application_no,title\n2024/0001,a\n"
    preview = client.post(
        "/files/import",
        headers=_auth(staff_a, firm_a),
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
    ).json()
    assert preview["duplicates"] == 0
    assert preview["valid_rows"] == 1

    result = client.post(
        "/files/import/confirm",
        headers=_auth(staff_a, firm_a),
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
        data={"session_token": preview["session_token"]},
    ).json()
    assert result["created"] == 1
    assert _files_in_firm(admin_engine, firm_a.id) == {"2024/0001"}


def test_import_emits_audit_events(client, admin_engine):
    firm_a, staff_a, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    csv_data = "application_no,title\n2024/0001,A\n2024/0002,B\n"
    preview = client.post(
        "/files/import",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
    ).json()
    before = _audit_count(admin_engine)
    client.post(
        "/files/import/confirm",
        headers=headers,
        files={"file": ("matters.csv", _csv_bytes(csv_data), "text/csv")},
        data={"session_token": preview["session_token"]},
    )
    assert _audit_count(admin_engine) - before == 2


def test_oversize_csv_returns_413(client, admin_engine):
    firm_a, staff_a, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    # Build a CSV just over the 2 MB limit.
    big = (
        "application_no,title\n"
        + "\n".join(f"2024/{i:04d},A" for i in range(200000))
    ).encode("utf-8")
    resp = client.post(
        "/files/import",
        headers=headers,
        files={"file": ("matters.csv", big, "text/csv")},
    )
    assert resp.status_code == 413


def test_wrong_content_type_returns_415(client, admin_engine):
    firm_a, staff_a, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    resp = client.post(
        "/files/import",
        headers=headers,
        files={"file": ("matters.csv", b"application_no,title\n2024/0001,A\n", "application/pdf")},
    )
    assert resp.status_code == 415
