"""Integration tests for fee/renewal tracking (spec 030).

Tests annuity computation from filing_date, fee schedule lookup, payment
recording, RLS isolation, and auth gating.
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import (
    AnnuityPayment,
    AuditEvent,
    FeeScheduleEntry,
    Firm,
    PatentFile,
    User,
)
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


def _seed_fees(admin_engine):
    """Seed minimal fee entries for testing (year 3 and 4)."""
    session = Session(admin_engine, expire_on_commit=False)
    for year, amount in [(3, 270.00), (4, 540.00), (5, 540.00)]:
        session.add(
            FeeScheduleEntry(
                fee_code=f"01.01.{year:02d}",
                description_tr=f"{year}. yıl yıllık ücret",
                annuity_year=year,
                base_amount=amount,
                vat_amount=0,
                statutory_charge=0,
                total_amount=amount,
                currency="TRY",
                effective_from=date(2026, 1, 1),
                effective_to=None,
                source_description="test seed",
            )
        )
    session.commit()
    session.close()


def _seed_patent(admin_engine, firm_id, application_no, filing_date, title="Test Patent"):
    session = Session(admin_engine, expire_on_commit=False)
    file = PatentFile(
        firm_id=firm_id,
        application_no=application_no,
        title=title,
        filing_date=filing_date,
        ip_type="patent",
    )
    session.add(file)
    session.commit()
    session.close()
    return file.id


# --- Annuity computation ---


def test_list_annuities_computes_from_filing_date(admin_engine, client):
    """A patent filed 2020-06-15 has 3rd annuity due 2023-06-15, etc."""
    _seed_fees(admin_engine)
    firm, staff = _seed(admin_engine)
    _seed_patent(admin_engine, firm.id, "2020/12345", date(2020, 6, 15))
    headers = _auth(staff, firm)

    r = client.get("/api/annuities?years_ahead=20", headers=headers)
    assert r.status_code == 200
    annuities = r.json()
    # Should have years 3-20 (18 annuities)
    assert len(annuities) == 18
    # 3rd annuity due 2023-06-15
    year3 = next(a for a in annuities if a["annuity_year"] == 3)
    assert year3["due_date"] == "2023-06-15"
    # Grace deadline = due + 6 months = 2023-12-15
    assert year3["grace_deadline"] == "2023-12-15"
    assert year3["fee_total"] == 270.0
    assert year3["status"] == "unpaid"
    # 4th annuity due 2024-06-15, fee 540
    year4 = next(a for a in annuities if a["annuity_year"] == 4)
    assert year4["due_date"] == "2024-06-15"
    assert year4["fee_total"] == 540.0


def test_list_annuities_excludes_non_patents(admin_engine, client):
    """A trademark file returns no annuities."""
    _seed_fees(admin_engine)
    firm, staff = _seed(admin_engine)
    session = Session(admin_engine, expire_on_commit=False)
    session.add(
        PatentFile(
            firm_id=firm.id,
            application_no="2020/TM001",
            filing_date=date(2020, 1, 1),
            ip_type="trademark",
        )
    )
    session.commit()
    session.close()
    headers = _auth(staff, firm)

    r = client.get("/api/annuities?years_ahead=20", headers=headers)
    assert r.status_code == 200
    assert r.json() == []


def test_list_annuities_excludes_null_filing_date(admin_engine, client):
    """A patent with filing_date = NULL returns no annuities."""
    _seed_fees(admin_engine)
    firm, staff = _seed(admin_engine)
    session = Session(admin_engine, expire_on_commit=False)
    session.add(
        PatentFile(
            firm_id=firm.id,
            application_no="2020/NODATE",
            filing_date=None,
            ip_type="patent",
        )
    )
    session.commit()
    session.close()
    headers = _auth(staff, firm)

    r = client.get("/api/annuities?years_ahead=20", headers=headers)
    assert r.status_code == 200
    assert r.json() == []


def test_list_annuities_overdue_and_grace_flags(admin_engine, client):
    """Seed a patent with a past annuity; verify overdue/grace flags."""
    _seed_fees(admin_engine)
    firm, staff = _seed(admin_engine)
    # Filed 2020-01-01: 3rd annuity due 2023-01-01, grace 2023-07-01
    # Today is after due_date. If today <= grace_deadline -> in_grace.
    # If today > grace_deadline -> overdue (but still unpaid, not lapsed
    # in MVP since we don't auto-lapse).
    _seed_patent(admin_engine, firm.id, "2020/OLD", date(2020, 1, 1))
    headers = _auth(staff, firm)

    r = client.get("/api/annuities?years_ahead=20", headers=headers)
    annuities = r.json()
    year3 = next(a for a in annuities if a["annuity_year"] == 3)
    today = date.today()
    due = date.fromisoformat(year3["due_date"])
    grace = date.fromisoformat(year3["grace_deadline"])

    if today > grace:
        # Past grace period -> overdue, not in grace
        assert year3["is_overdue"] is True
        assert year3["is_in_grace"] is False
    elif today > due:
        # In grace period
        assert year3["is_overdue"] is False
        assert year3["is_in_grace"] is True
    else:
        # Not yet due
        assert year3["is_overdue"] is False
        assert year3["is_in_grace"] is False


# --- Payment recording ---


def test_record_payment_sets_paid_and_audits(admin_engine, client):
    """POST a payment, verify status = paid and an annuity.pay audit event exists."""
    _seed_fees(admin_engine)
    firm, staff = _seed(admin_engine)
    file_id = _seed_patent(admin_engine, firm.id, "2020/PAY", date(2020, 3, 15))
    headers = _auth(staff, firm)

    r = client.post(
        f"/api/annuities/{file_id}/3/pay",
        json={
            "paid_date": "2023-03-10",
            "paid_amount": 270.00,
            "is_grace_period": False,
        },
        headers=headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "paid"
    assert body["paid_date"] == "2023-03-10"
    assert body["paid_amount"] == 270.0

    # Verify audit event
    session = Session(admin_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    events = session.query(AuditEvent).filter(AuditEvent.action == "annuity.pay").all()
    assert len(events) == 1
    assert events[0].target_type == "annuity_payment"
    session.close()


def test_record_payment_404_for_non_patent(admin_engine, client):
    """POST to a trademark file returns 404."""
    _seed_fees(admin_engine)
    firm, staff = _seed(admin_engine)
    session = Session(admin_engine, expire_on_commit=False)
    tm = PatentFile(
        firm_id=firm.id,
        application_no="2020/TM",
        filing_date=date(2020, 1, 1),
        ip_type="trademark",
    )
    session.add(tm)
    session.commit()
    session.close()
    headers = _auth(staff, firm)

    r = client.post(
        f"/api/annuities/{tm.id}/3/pay",
        json={"paid_date": "2023-01-01", "paid_amount": 270.0},
        headers=headers,
    )
    assert r.status_code == 404


def test_record_payment_422_for_invalid_year(admin_engine, client):
    """POST with annuity_year = 2 or 21 returns 422."""
    _seed_fees(admin_engine)
    firm, staff = _seed(admin_engine)
    file_id = _seed_patent(admin_engine, firm.id, "2020/YR", date(2020, 1, 1))
    headers = _auth(staff, firm)

    for bad_year in [2, 21]:
        r = client.post(
            f"/api/annuities/{file_id}/{bad_year}/pay",
            json={"paid_date": "2023-01-01", "paid_amount": 270.0},
            headers=headers,
        )
        assert r.status_code == 422


# --- Fee schedule ---


def test_fee_schedule_list_returns_active(admin_engine, client):
    """Seed two entries for the same fee_code with different effective_from;
    verify only the active one is returned."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)
    session = Session(admin_engine, expire_on_commit=False)
    # Old entry (closed)
    session.add(
        FeeScheduleEntry(
            fee_code="01.01.03",
            description_tr="3. yıl (old)",
            annuity_year=3,
            base_amount=200.0,
            total_amount=200.0,
            effective_from=date(2025, 1, 1),
            effective_to=date(2025, 12, 31),
        )
    )
    # Active entry
    session.add(
        FeeScheduleEntry(
            fee_code="01.01.03",
            description_tr="3. yıl (2026)",
            annuity_year=3,
            base_amount=270.0,
            total_amount=270.0,
            effective_from=date(2026, 1, 1),
            effective_to=None,
        )
    )
    session.commit()
    session.close()

    r = client.get("/api/fee-schedule", headers=headers)
    assert r.status_code == 200
    entries = r.json()
    # The old entry (effective_to = 2025-12-31) should NOT appear
    active = [e for e in entries if e["fee_code"] == "01.01.03"]
    assert len(active) == 1
    assert active[0]["description_tr"] == "3. yıl (2026)"
    assert active[0]["total_amount"] == 270.0


def test_fee_schedule_create_closes_previous(admin_engine, client):
    """Create a new entry for an existing fee_code; verify the old entry's
    effective_to is set."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)
    session = Session(admin_engine, expire_on_commit=False)
    old = FeeScheduleEntry(
        fee_code="01.01.03",
        description_tr="3. yıl (old)",
        annuity_year=3,
        base_amount=270.0,
        total_amount=270.0,
        effective_from=date(2026, 1, 1),
        effective_to=None,
    )
    session.add(old)
    session.commit()
    session.close()

    r = client.post(
        "/api/fee-schedule",
        json={
            "fee_code": "01.01.03",
            "description_tr": "3. yıl (2027)",
            "annuity_year": 3,
            "base_amount": 350.0,
            "total_amount": 350.0,
            "effective_from": "2027-01-01",
        },
        headers=headers,
    )
    assert r.status_code == 201
    # Verify old entry is closed
    session = Session(admin_engine)
    entries = session.query(FeeScheduleEntry).filter(FeeScheduleEntry.fee_code == "01.01.03").all()
    assert len(entries) == 2
    old_entry = next(e for e in entries if e.description_tr == "3. yıl (old)")
    assert old_entry.effective_to == date(2026, 12, 31)
    session.close()


# --- RLS and auth ---


def test_rls_isolation(admin_engine, client):
    """Firm A's annuity_payments are not visible to Firm B."""
    _seed_fees(admin_engine)
    firm_a, staff_a = _seed(admin_engine, firm_name="Firm A")
    firm_b, staff_b = _seed(admin_engine, firm_name="Firm B")
    file_a = _seed_patent(admin_engine, firm_a.id, "2020/A", date(2020, 1, 1))
    _seed_patent(admin_engine, firm_b.id, "2020/B", date(2020, 1, 1))

    # Firm A records a payment
    r = client.post(
        f"/api/annuities/{file_a}/3/pay",
        json={"paid_date": "2023-01-15", "paid_amount": 270.0},
        headers=_auth(staff_a, firm_a),
    )
    assert r.status_code == 200

    # Firm B lists annuities -- should NOT see Firm A's payment
    r = client.get("/api/annuities?years_ahead=20", headers=_auth(staff_b, firm_b))
    assert r.status_code == 200
    annuities = r.json()
    # Firm B's patent should show year 3 as unpaid
    year3 = next(a for a in annuities if a["annuity_year"] == 3)
    assert year3["status"] == "unpaid"
    assert year3["paid_date"] is None


def test_non_staff_cannot_access(admin_engine, client):
    """Client token gets 403 on all annuity endpoints."""
    _seed_fees(admin_engine)
    firm, staff = _seed(admin_engine)
    file_id = _seed_patent(admin_engine, firm.id, "2020/CL", date(2020, 1, 1))

    # Create a client user
    session = Session(admin_engine, expire_on_commit=False)
    client_user = User(
        firm_id=firm.id,
        email="client@testfirm.com",
        password_hash=hash_password("test123456"),
        role="client",
    )
    session.add(client_user)
    session.commit()
    session.close()

    client_headers = {
        "Authorization": f"Bearer {create_access_token(user_id=client_user.id, firm_id=firm.id)}"
    }

    # GET list
    r = client.get("/api/annuities", headers=client_headers)
    assert r.status_code == 403
    # GET single file
    r = client.get(f"/api/annuities/{file_id}", headers=client_headers)
    assert r.status_code == 403
    # POST payment
    r = client.post(
        f"/api/annuities/{file_id}/3/pay",
        json={"paid_date": "2023-01-01", "paid_amount": 270.0},
        headers=client_headers,
    )
    assert r.status_code == 403
    # Fee schedule
    r = client.get("/api/fee-schedule", headers=client_headers)
    assert r.status_code == 403
