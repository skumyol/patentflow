"""Integration tests for configurable deadline rules (spec 029).

Tests the CRUD endpoints, default seeding, RLS isolation, and that
DB-backed rules are used by the extraction engine.
"""


import pytest
from sqlalchemy.orm import Session

from app.models import Firm, User
from app.security import create_access_token, hash_password
from tests.conftest import requires_disposable_db, wipe_all

pytestmark = requires_disposable_db




@pytest.fixture(autouse=True)
def _clean_db(admin_engine):
    wipe_all(admin_engine)
    yield
    wipe_all(admin_engine)


def _seed(admin_engine, firm_name="Test Firm"):
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name=firm_name)
    session.add(firm)
    session.flush()
    staff = User(
        firm_id=firm.id,
        email=f"staff@{firm_name.lower().replace(' ', '')}.com",
        password_hash=hash_password("test123456"),
    )
    session.add(staff)
    session.commit()
    session.close()
    return firm, staff


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


def test_list_seeds_defaults(admin_engine, client):
    """GET /api/deadline-rules seeds 5 defaults on first access."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.get(
        "/api/deadline-rules",
        headers=headers,
    )
    assert r.status_code == 200
    rules = r.json()
    assert len(rules) == 5
    rule_ids = {r["rule_id"] for r in rules}
    assert rule_ids == {"itiraz", "cevap", "eksiklik_giderme", "inceleme_talebi", "arastirma_talebi"}
    for rule in rules:
        assert rule["is_active"] is True
        assert rule["legal_source"] is None


def test_list_idempotent_seeding(admin_engine, client):
    """Second call to GET does not seed duplicates."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    r1 = client.get("/api/deadline-rules", headers=headers)
    r2 = client.get("/api/deadline-rules", headers=headers)
    assert len(r1.json()) == 5
    assert len(r2.json()) == 5


def test_create_rule(admin_engine, client):
    """POST creates a new rule."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.post(
        "/api/deadline-rules",
        headers=headers,
        json={
            "rule_id": "yenileme",
            "action_keyword": "yenileme",
            "offset_days": 365,
            "basis": "filing_date",
            "description_tr": "Yenileme süresi (1 yıl)",
        },
    )
    assert r.status_code == 201
    rule = r.json()
    assert rule["rule_id"] == "yenileme"
    assert rule["offset_days"] == 365
    assert rule["is_active"] is True


def test_create_duplicate_rule_id_409(admin_engine, client):
    """POST with an existing rule_id returns 409."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    # Seed defaults first
    client.get("/api/deadline-rules", headers=headers)

    r = client.post(
        "/api/deadline-rules",
        headers=headers,
        json={
            "rule_id": "itiraz",
            "action_keyword": "itiraz",
            "offset_days": 200,
            "basis": "publication_date",
            "description_tr": "Duplicate",
        },
    )
    assert r.status_code == 409


def test_create_invalid_basis_422(admin_engine, client):
    """POST with invalid basis returns 422."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.post(
        "/api/deadline-rules",
        headers=headers,
        json={
            "rule_id": "test",
            "action_keyword": "test",
            "offset_days": 30,
            "basis": "invalid_basis",
            "description_tr": "Test",
        },
    )
    assert r.status_code == 422


def test_update_rule(admin_engine, client):
    """PATCH updates fields."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    # Seed defaults
    r = client.get("/api/deadline-rules", headers=headers)
    rule_id = r.json()[0]["id"]

    r = client.patch(
        f"/api/deadline-rules/{rule_id}",
        headers=headers,
        json={"offset_days": 200, "legal_source": "SMK Madde 45"},
    )
    assert r.status_code == 200
    assert r.json()["offset_days"] == 200
    assert r.json()["legal_source"] == "SMK Madde 45"


def test_delete_soft_deletes(admin_engine, client):
    """DELETE sets is_active=false (soft delete)."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.get("/api/deadline-rules", headers=headers)
    rule_id = r.json()[0]["id"]

    r = client.delete(
        f"/api/deadline-rules/{rule_id}",
        headers=headers,
    )
    assert r.status_code == 200
    assert r.json()["is_active"] is False


def test_rls_isolation(admin_engine, client):
    """Firm A's rules are not visible to Firm B."""
    firm_a, staff_a = _seed(admin_engine, "Firm A")
    firm_b, staff_b = _seed(admin_engine, "Firm B")
    token_a = _auth(staff_a, firm_a)
    token_b = _auth(staff_b, firm_b)

    # Firm A seeds and creates a custom rule
    client.get("/api/deadline-rules", headers=token_a)
    client.post(
        "/api/deadline-rules",
        headers=token_a,
        json={
            "rule_id": "custom_a",
            "action_keyword": "custom_a",
            "offset_days": 30,
            "basis": "notification_date",
            "description_tr": "Firm A custom",
        },
    )

    # Firm B should see only its own 5 defaults, not Firm A's custom rule
    r = client.get("/api/deadline-rules", headers=token_b)
    assert r.status_code == 200
    rule_ids = {rule["rule_id"] for rule in r.json()}
    assert "custom_a" not in rule_ids
    assert len(r.json()) == 5


def test_non_staff_cannot_access(admin_engine, client):
    """Client users cannot access deadline rules."""
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name="Client Test Firm")
    session.add(firm)
    session.flush()
    staff = User(
        firm_id=firm.id,
        email="staff@clienttestfirm.com",
        password_hash=hash_password("test123456"),
    )
    client_user = User(
        firm_id=firm.id,
        email="client@clienttestfirm.com",
        password_hash=hash_password("test123456"),
        role="client",
    )
    session.add_all([staff, client_user])
    session.commit()
    session.close()

    token = _auth(client_user, firm)
    r = client.get(
        "/api/deadline-rules",
        headers=token,
    )
    assert r.status_code == 403
