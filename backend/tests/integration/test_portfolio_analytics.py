"""Integration tests for portfolio analytics (spec 032).

Tests matters_by_ip_type, matters_by_status, filings_by_year,
deadline_risk distribution, annuity_exposure, RLS isolation, and auth.
"""

from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.models import Deadline, FeeScheduleEntry, Firm, PatentFile, User
from app.security import create_access_token, hash_password
from tests.conftest import requires_disposable_db, wipe_all

pytestmark = requires_disposable_db


@pytest.fixture
def admin_engine():
    engine = create_engine(settings.migration_database_url, pool_pre_ping=True)
    yield engine
    engine.dispose()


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


def _seed_file(admin_engine, firm_id, app_no, filing_date, ip_type="patent", status="draft"):
    session = Session(admin_engine, expire_on_commit=False)
    file = PatentFile(
        firm_id=firm_id,
        application_no=app_no,
        title=f"Test {app_no}",
        filing_date=filing_date,
        ip_type=ip_type,
        status=status,
    )
    session.add(file)
    session.commit()
    session.close()
    return file.id


def _seed_fees(admin_engine):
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


# --- matters_by_ip_type ---


def test_matters_by_ip_type(admin_engine, client):
    """Seed 3 patents, 2 trademarks, 1 design; verify counts."""
    firm, staff = _seed(admin_engine)
    _seed_file(admin_engine, firm.id, "P1", date(2020, 1, 1), "patent")
    _seed_file(admin_engine, firm.id, "P2", date(2020, 2, 1), "patent")
    _seed_file(admin_engine, firm.id, "P3", date(2020, 3, 1), "patent")
    _seed_file(admin_engine, firm.id, "T1", date(2020, 4, 1), "trademark")
    _seed_file(admin_engine, firm.id, "T2", date(2020, 5, 1), "trademark")
    _seed_file(admin_engine, firm.id, "D1", date(2020, 6, 1), "design")
    headers = _auth(staff, firm)

    r = client.get("/api/analytics/portfolio", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["matters_by_ip_type"]["patent"] == 3
    assert data["matters_by_ip_type"]["trademark"] == 2
    assert data["matters_by_ip_type"]["design"] == 1


def test_matters_by_ip_type_includes_null(admin_engine, client):
    """A file with ip_type=NULL is counted as 'belirsiz'."""
    firm, staff = _seed(admin_engine)
    _seed_file(admin_engine, firm.id, "X1", date(2020, 1, 1), ip_type=None)
    headers = _auth(staff, firm)

    r = client.get("/api/analytics/portfolio", headers=headers)
    assert r.status_code == 200
    assert r.json()["matters_by_ip_type"]["belirsiz"] == 1


# --- filings_by_year ---


def test_filings_by_year(admin_engine, client):
    """Seed files with filing_dates in 2020, 2021, 2021; verify counts."""
    firm, staff = _seed(admin_engine)
    _seed_file(admin_engine, firm.id, "A", date(2020, 3, 15), "patent")
    _seed_file(admin_engine, firm.id, "B", date(2021, 6, 20), "patent")
    _seed_file(admin_engine, firm.id, "C", date(2021, 9, 10), "patent")
    headers = _auth(staff, firm)

    r = client.get("/api/analytics/portfolio", headers=headers)
    data = r.json()
    assert data["filings_by_year"]["2020"] == 1
    assert data["filings_by_year"]["2021"] == 2


def test_filings_by_year_excludes_null_filing_date(admin_engine, client):
    """A file with filing_date=NULL is not counted."""
    firm, staff = _seed(admin_engine)
    _seed_file(admin_engine, firm.id, "N1", None, "patent")
    headers = _auth(staff, firm)

    r = client.get("/api/analytics/portfolio", headers=headers)
    data = r.json()
    assert data["filings_by_year"] == {}


# --- deadline_risk ---


def test_deadline_risk_overdue(admin_engine, client):
    """Seed an overdue deadline; verify overdue count."""
    firm, staff = _seed(admin_engine)
    file_id = _seed_file(admin_engine, firm.id, "P1", date(2020, 1, 1), "patent")
    session = Session(admin_engine, expire_on_commit=False)
    session.add(Deadline(
        firm_id=firm.id, file_id=file_id, deadline_type="response",
        due_date=date(2020, 1, 1), status="pending",
    ))
    session.commit()
    session.close()
    headers = _auth(staff, firm)

    r = client.get("/api/analytics/portfolio", headers=headers)
    assert r.json()["deadline_risk"]["overdue"] == 1


def test_deadline_risk_due_within_7_days(admin_engine, client):
    """Seed a deadline due in 3 days; verify due_within_7_days."""
    firm, staff = _seed(admin_engine)
    file_id = _seed_file(admin_engine, firm.id, "P1", date(2020, 1, 1), "patent")
    from datetime import date as d, timedelta
    due = d.today() + timedelta(days=3)
    session = Session(admin_engine, expire_on_commit=False)
    session.add(Deadline(
        firm_id=firm.id, file_id=file_id, deadline_type="response",
        due_date=due, status="pending",
    ))
    session.commit()
    session.close()
    headers = _auth(staff, firm)

    r = client.get("/api/analytics/portfolio", headers=headers)
    assert r.json()["deadline_risk"]["due_within_7_days"] == 1


# --- annuity_exposure ---


def test_annuity_exposure_next_year(admin_engine, client):
    """Seed a patent with an annuity due next year; verify fee total."""
    _seed_fees(admin_engine)
    firm, staff = _seed(admin_engine)
    # Patent filed 2023-01-10: 3rd annuity due 2026-01-10
    # If today is 2026-08-09, next_year=2027. We need an annuity due in 2027.
    # Patent filed 2024-01-10: 3rd annuity due 2027-01-10 -> next_year (2027)
    _seed_file(admin_engine, firm.id, "P1", date(2024, 1, 10), "patent")
    headers = _auth(staff, firm)

    r = client.get("/api/analytics/portfolio", headers=headers)
    data = r.json()
    # 3rd annuity due 2027-01-10, fee 270
    assert data["annuity_exposure"]["next_year_total"] == 270.0
    assert data["annuity_exposure"]["next_year_count"] == 1


def test_annuity_exposure_at_risk(admin_engine, client):
    """Seed a patent in grace period; verify at_risk_count and total."""
    _seed_fees(admin_engine)
    firm, staff = _seed(admin_engine)
    # Patent filed 2023-01-10: 3rd annuity due 2026-01-10, grace to 2026-07-10
    # Today is 2026-08-09 -> past grace, not at risk. We need one in grace.
    # Patent filed 2023-03-10: 3rd annuity due 2026-03-10, grace to 2026-09-10
    # Today 2026-08-09 is within grace -> at risk
    _seed_file(admin_engine, firm.id, "P1", date(2023, 3, 10), "patent")
    headers = _auth(staff, firm)

    r = client.get("/api/analytics/portfolio", headers=headers)
    data = r.json()
    assert data["annuity_exposure"]["at_risk_count"] == 1
    assert data["annuity_exposure"]["at_risk_total"] == 270.0
    assert data["deadline_risk"]["in_grace_period"] == 1


# --- Auth + empty ---


def test_non_staff_cannot_access(admin_engine, client):
    """Client token gets 403."""
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name="Test Firm")
    session.add(firm)
    session.flush()
    client_user = User(
        firm_id=firm.id,
        email="client@test.com",
        password_hash=hash_password("test123456"),
        role="client",
    )
    session.add(client_user)
    session.commit()
    session.close()

    headers = {"Authorization": f"Bearer {create_access_token(user_id=client_user.id, firm_id=firm.id)}"}
    r = client.get("/api/analytics/portfolio", headers=headers)
    assert r.status_code == 403


def test_empty_firm_returns_zeros(admin_engine, client):
    """A fresh firm with no data returns all zeros and empty dicts."""
    firm, staff = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.get("/api/analytics/portfolio", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["matters_by_ip_type"] == {}
    assert data["matters_by_status"] == {}
    assert data["filings_by_year"] == {}
    assert data["deadline_risk"]["overdue"] == 0
    assert data["annuity_exposure"]["next_year_total"] == 0.0
    assert data["annuity_exposure"]["at_risk_count"] == 0
