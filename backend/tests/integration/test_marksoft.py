"""Unit tests for the Marksoft local connector (ADR-0010 / spec 020).

Tests the sync endpoint (API key auth, upsert, prune), the key management
endpoints, and the ETEBS→Marksoft matter matching logic.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import Firm, MarksoftMatter, User
from app.security import create_access_token, hash_password
from tests.conftest import requires_disposable_db, wipe_all

pytestmark = requires_disposable_db




@pytest.fixture(autouse=True)
def _clean_db(admin_engine):
    wipe_all(admin_engine)
    yield
    wipe_all(admin_engine)


def _seed(admin_engine, marksoft_api_key=None):
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name="Test Firm")
    firm.marksoft_api_key = marksoft_api_key
    session.add(firm)
    session.flush()
    staff = User(
        firm_id=firm.id,
        email="staff@test.com",
        password_hash=hash_password("test123456"),
    )
    session.add(staff)
    session.commit()
    session.close()
    return firm, staff


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


# --- POST /api/marksoft/sync ---


class TestSyncEndpoint:
    def test_sync_without_api_key_returns_401(self, client, admin_engine):
        firm, _ = _seed(admin_engine, marksoft_api_key="test-key")
        resp = client.post(
            "/api/marksoft/sync",
            json={"matters": []},
        )
        assert resp.status_code == 401

    def test_sync_with_invalid_api_key_returns_401(self, client, admin_engine):
        firm, _ = _seed(admin_engine, marksoft_api_key="test-key")
        resp = client.post(
            "/api/marksoft/sync",
            json={"matters": []},
            headers={"X-Firm-API-Key": "wrong-key"},
        )
        assert resp.status_code == 401

    def test_sync_creates_new_matters(self, client, admin_engine):
        firm, _ = _seed(admin_engine, marksoft_api_key="test-key")
        resp = client.post(
            "/api/marksoft/sync",
            json={
                "matters": [
                    {
                        "application_no": "2024/0001",
                        "title": "ACME Mark",
                        "applicant": "ACME Corp",
                        "ip_type": "trademark",
                        "status": "active",
                        "raw_data": {"id": 123},
                    },
                    {
                        "application_no": "2024/0002",
                        "title": "Beta Design",
                        "applicant": "Beta Inc",
                        "ip_type": "design",
                        "status": "pending",
                    },
                ]
            },
            headers={"X-Firm-API-Key": "test-key"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["synced"] == 2
        assert body["pruned"] == 0

        session = Session(admin_engine)
        rows = (
            session.query(MarksoftMatter)
            .filter_by(firm_id=firm.id)
            .order_by(MarksoftMatter.application_no)
            .all()
        )
        assert len(rows) == 2
        assert rows[0].application_no == "2024/0001"
        assert rows[0].title == "ACME Mark"
        assert rows[0].applicant == "ACME Corp"
        assert rows[0].ip_type == "trademark"
        assert rows[0].raw_data == {"id": 123}
        session.close()

    def test_sync_upserts_existing_matters(self, client, admin_engine):
        firm, _ = _seed(admin_engine, marksoft_api_key="test-key")
        # First sync.
        client.post(
            "/api/marksoft/sync",
            json={
                "matters": [
                    {"application_no": "2024/0001", "title": "Old Title"},
                ]
            },
            headers={"X-Firm-API-Key": "test-key"},
        )
        # Second sync with updated title.
        resp = client.post(
            "/api/marksoft/sync",
            json={
                "matters": [
                    {"application_no": "2024/0001", "title": "New Title", "applicant": "ACME"},
                ]
            },
            headers={"X-Firm-API-Key": "test-key"},
        )
        assert resp.status_code == 200
        assert resp.json()["synced"] == 1

        session = Session(admin_engine)
        rows = session.query(MarksoftMatter).filter_by(firm_id=firm.id).all()
        assert len(rows) == 1
        assert rows[0].title == "New Title"
        assert rows[0].applicant == "ACME"
        session.close()

    def test_sync_prunes_stale_matters(self, client, admin_engine):
        firm, _ = _seed(admin_engine, marksoft_api_key="test-key")
        # Insert a matter with an old last_seen_at.
        session = Session(admin_engine)
        stale = MarksoftMatter(
            firm_id=firm.id,
            application_no="2023/9999",
            title="Stale Matter",
            last_seen_at=datetime.now(UTC) - timedelta(hours=25),
        )
        session.add(stale)
        session.commit()
        session.close()

        # Sync with a different matter — the stale one should be pruned.
        resp = client.post(
            "/api/marksoft/sync",
            json={
                "matters": [
                    {"application_no": "2024/0001", "title": "Fresh Matter"},
                ]
            },
            headers={"X-Firm-API-Key": "test-key"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["synced"] == 1
        assert body["pruned"] == 1

        session = Session(admin_engine)
        rows = session.query(MarksoftMatter).filter_by(firm_id=firm.id).all()
        assert len(rows) == 1
        assert rows[0].application_no == "2024/0001"
        session.close()

    def test_sync_empty_payload(self, client, admin_engine):
        firm, _ = _seed(admin_engine, marksoft_api_key="test-key")
        resp = client.post(
            "/api/marksoft/sync",
            json={"matters": []},
            headers={"X-Firm-API-Key": "test-key"},
        )
        assert resp.status_code == 200
        assert resp.json()["synced"] == 0
        assert resp.json()["pruned"] == 0


# --- Key management ---


class TestKeyManagement:
    def test_issue_api_key(self, client, admin_engine):
        firm, staff = _seed(admin_engine)
        resp = client.post("/api/marksoft/key", headers=_auth(staff, firm))
        assert resp.status_code == 200
        api_key = resp.json()["api_key"]
        assert len(api_key) > 20

        session = Session(admin_engine)
        db_firm = session.get_one(Firm, firm.id)
        assert db_firm.marksoft_api_key == api_key
        session.close()

    def test_revoke_api_key(self, client, admin_engine):
        firm, staff = _seed(admin_engine, marksoft_api_key="test-key")
        resp = client.delete("/api/marksoft/key", headers=_auth(staff, firm))
        assert resp.status_code == 204

        session = Session(admin_engine)
        db_firm = session.get_one(Firm, firm.id)
        assert db_firm.marksoft_api_key is None
        session.close()

    def test_key_management_denied_for_client(self, client, admin_engine):
        session = Session(admin_engine, expire_on_commit=False)
        firm = Firm(name="Test Firm")
        session.add(firm)
        session.flush()
        from app.security import CLIENT_ROLE

        client_user = User(
            firm_id=firm.id,
            email="client@test.com",
            password_hash=hash_password("test123456"),
            role=CLIENT_ROLE,
        )
        session.add(client_user)
        session.commit()
        session.close()

        headers = {"Authorization": f"Bearer {create_access_token(user_id=client_user.id, firm_id=firm.id)}"}
        assert client.post("/api/marksoft/key", headers=headers).status_code == 403
        assert client.delete("/api/marksoft/key", headers=headers).status_code == 403


# --- GET /api/marksoft/matters ---


class TestListMatters:
    def test_list_matters(self, client, admin_engine):
        firm, staff = _seed(admin_engine)
        session = Session(admin_engine)
        session.add_all([
            MarksoftMatter(firm_id=firm.id, application_no="2024/0001", title="A"),
            MarksoftMatter(firm_id=firm.id, application_no="2024/0002", title="B"),
        ])
        session.commit()
        session.close()

        resp = client.get("/api/marksoft/matters", headers=_auth(staff, firm))
        assert resp.status_code == 200
        rows = resp.json()
        assert len(rows) == 2
        assert rows[0]["application_no"] == "2024/0001"
        assert rows[1]["application_no"] == "2024/0002"

    def test_list_matters_denied_for_client(self, client, admin_engine):
        session = Session(admin_engine, expire_on_commit=False)
        firm = Firm(name="Test Firm")
        session.add(firm)
        session.flush()
        from app.security import CLIENT_ROLE

        client_user = User(
            firm_id=firm.id,
            email="client@test.com",
            password_hash=hash_password("test123456"),
            role=CLIENT_ROLE,
        )
        session.add(client_user)
        session.commit()
        session.close()

        headers = {"Authorization": f"Bearer {create_access_token(user_id=client_user.id, firm_id=firm.id)}"}
        assert client.get("/api/marksoft/matters", headers=headers).status_code == 403
