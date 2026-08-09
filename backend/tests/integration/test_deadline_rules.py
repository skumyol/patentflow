"""Integration tests for configurable deadline rules (spec 029).

Tests the CRUD endpoints, default seeding, RLS isolation, and that
DB-backed rules are used by the extraction engine.
"""


from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import engine as rls_engine
from app.extraction import ExtractedData, create_deadline_from_extraction
from app.models import AuditEvent, Deadline, DeadlineRuleConfig, Firm, PatentFile, User
from app.security import create_access_token, hash_password
from tests.conftest import requires_disposable_db, wipe_all

pytestmark = requires_disposable_db

_SET_FIRM_ID = text("SELECT set_config('app.firm_id', :fid, true)")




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


def _firm_session(firm_id):
    """An RLS-scoped session (app.firm_id set) on the restricted engine,
    mirroring app.tasks._get_worker_session. Used to call
    create_deadline_from_extraction directly with db+firm_id."""
    s = Session(rls_engine)
    s.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
    return s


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


# --- Extraction integration (AC #5, #6, #7) ---


def test_extraction_uses_db_backed_rule(admin_engine, client):
    """A firm-created rule is immediately used by the extraction engine
    (AC #5, #6)."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    # Create a custom rule via the API (seeds defaults first is not needed;
    # POST works on an empty table).
    r = client.post(
        "/api/deadline-rules",
        headers=headers,
        json={
            "rule_id": "ozel_kural",
            "action_keyword": "özel kural",
            "offset_days": 30,
            "basis": "notification_date",
            "description_tr": "Özel kural (30 gün)",
        },
    )
    assert r.status_code == 201

    # A patent file for the deadline to attach to.
    session = Session(admin_engine, expire_on_commit=False)
    file = PatentFile(
        firm_id=firm.id,
        application_no="2024/00001",
        title="Test dosyası",
    )
    session.add(file)
    session.commit()
    session.close()

    notif_date = date(2026, 1, 15)
    parsed = ExtractedData(action="özel kural", dates=[notif_date])

    db = _firm_session(firm.id)
    try:
        deadline = create_deadline_from_extraction(
            file.id, parsed, db=db, firm_id=firm.id
        )
        assert deadline is not None
        assert deadline.rule_id == "ozel_kural"
        assert deadline.offset_days == 30
        assert deadline.due_date == notif_date + timedelta(days=30)
        assert deadline.status == "needs_review"  # legal_source is None
        assert deadline.confidence == "low"
    finally:
        db.rollback()
        db.close()


def test_extraction_skips_inactive_rule(admin_engine, client):
    """A soft-deleted (inactive) rule is not matched by extraction (AC #7).
    The firm has rows, so the pre-seed fallback does NOT apply."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    # Seed defaults, then soft-delete the 'cevap' rule.
    r = client.get("/api/deadline-rules", headers=headers)
    cevap = next(rule for rule in r.json() if rule["rule_id"] == "cevap")
    client.delete(f"/api/deadline-rules/{cevap['id']}", headers=headers)

    # A file for the deadline.
    session = Session(admin_engine, expire_on_commit=False)
    file = PatentFile(
        firm_id=firm.id,
        application_no="2024/00002",
        title="Test dosyası 2",
    )
    session.add(file)
    session.commit()
    session.close()

    notif_date = date(2026, 2, 1)
    parsed = ExtractedData(action="cevap", dates=[notif_date])

    db = _firm_session(firm.id)
    try:
        deadline = create_deadline_from_extraction(
            file.id, parsed, db=db, firm_id=firm.id
        )
        # 'cevap' is inactive and the firm has rows, so no fallback — the
        # inactive rule is not matched.
        assert deadline is None
    finally:
        db.rollback()
        db.close()


def test_extraction_falls_back_to_hardcoded_pre_seed(admin_engine):
    """Before the firm ever opens the rules UI (zero rows), extraction
    falls back to the hardcoded RULES list so rule-derived deadlines are
    not silently dropped."""
    firm, _staff = _seed(admin_engine)

    session = Session(admin_engine, expire_on_commit=False)
    file = PatentFile(
        firm_id=firm.id,
        application_no="2024/00003",
        title="Test dosyası 3",
    )
    session.add(file)
    session.commit()
    session.close()

    notif_date = date(2026, 3, 10)
    parsed = ExtractedData(action="cevap", dates=[notif_date])

    db = _firm_session(firm.id)
    try:
        deadline = create_deadline_from_extraction(
            file.id, parsed, db=db, firm_id=firm.id
        )
        assert deadline is not None
        # Hardcoded 'cevap' rule: 90 days from notification_date.
        assert deadline.rule_id == "cevap"
        assert deadline.offset_days == 90
        assert deadline.due_date == notif_date + timedelta(days=90)
    finally:
        db.rollback()
        db.close()


# --- Audit events ---


def test_audit_events_on_crud(admin_engine, client):
    """create/update/delete each record an audit event (AC #3, #4)."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    # create
    r = client.post(
        "/api/deadline-rules",
        headers=headers,
        json={
            "rule_id": "denetim",
            "action_keyword": "denetim",
            "offset_days": 45,
            "basis": "notification_date",
            "description_tr": "Denetim süresi",
        },
    )
    assert r.status_code == 201
    rule_db_id = r.json()["id"]

    # update
    client.patch(
        f"/api/deadline-rules/{rule_db_id}",
        headers=headers,
        json={"offset_days": 60},
    )

    # delete (soft)
    client.delete(f"/api/deadline-rules/{rule_db_id}", headers=headers)

    session = Session(admin_engine, expire_on_commit=False)
    actions = (
        session.query(AuditEvent)
        .filter_by(firm_id=firm.id, target_type="deadline_rule_config")
        .all()
    )
    session.close()
    action_names = {a.action for a in actions}
    assert "deadline_rule.create" in action_names
    assert "deadline_rule.update" in action_names
    assert "deadline_rule.delete" in action_names


# --- Cross-firm 404 on write paths ---


def test_cross_firm_patch_404(admin_engine, client):
    """PATCHing firm A's rule with firm B's token returns 404 (RLS)."""
    firm_a, staff_a = _seed(admin_engine, "Firm A")
    firm_b, staff_b = _seed(admin_engine, "Firm B")
    token_a = _auth(staff_a, firm_a)
    token_b = _auth(staff_b, firm_b)

    r = client.get("/api/deadline-rules", headers=token_a)
    rule_id = r.json()[0]["id"]

    r = client.patch(
        f"/api/deadline-rules/{rule_id}",
        headers=token_b,
        json={"offset_days": 999},
    )
    assert r.status_code == 404


def test_cross_firm_delete_404(admin_engine, client):
    """DELETEing firm A's rule with firm B's token returns 404 (RLS)."""
    firm_a, staff_a = _seed(admin_engine, "Firm A")
    firm_b, staff_b = _seed(admin_engine, "Firm B")
    token_a = _auth(staff_a, firm_a)
    token_b = _auth(staff_b, firm_b)

    r = client.get("/api/deadline-rules", headers=token_a)
    rule_id = r.json()[0]["id"]

    r = client.delete(f"/api/deadline-rules/{rule_id}", headers=token_b)
    assert r.status_code == 404


# --- updated_at advances on PATCH ---


def test_updated_at_advances_on_patch(admin_engine, client):
    """PATCH advances updated_at (the model uses onupdate=func.now())."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    # Seed defaults.
    r = client.get("/api/deadline-rules", headers=headers)
    rule = r.json()[0]

    # Pin both timestamps to a fixed old value via admin_engine so the
    # assertion is deterministic (not same-second flaky).
    session = Session(admin_engine, expire_on_commit=False)
    old = datetime(2020, 1, 1, tzinfo=UTC)
    db_rule = session.get(DeadlineRuleConfig, rule["id"])
    db_rule.created_at = old
    db_rule.updated_at = old
    session.commit()
    session.close()

    # PATCH via the API (goes through the ORM, triggering onupdate).
    r = client.patch(
        f"/api/deadline-rules/{rule['id']}",
        headers=headers,
        json={"offset_days": 123},
    )
    assert r.status_code == 200

    session = Session(admin_engine, expire_on_commit=False)
    db_rule = session.get(DeadlineRuleConfig, rule["id"])
    assert db_rule.created_at == old  # unchanged
    assert db_rule.updated_at > old  # advanced by onupdate
    session.close()
