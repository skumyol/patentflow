"""Shared fixtures for integration tests.

Provides a function-scoped TestClient and admin_engine to all integration
test files, eliminating duplicate fixture definitions. The client is
function-scoped (not session-scoped) because the Procrastinate listener
holds database locks that conflict with TRUNCATE between tests.
Starting/stopping the client per test is ~1s overhead but guarantees
clean isolation.

Also provides shared `seed_firm` and `auth_headers` helpers and an
autouse `_clean_db` fixture, so individual test files don't need to
redefine the same boilerplate.
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import Firm, PatentFile, User
from app.security import create_access_token, hash_password
from tests.conftest import TABLES_IN_DELETE_ORDER

# DELETE FROM is used instead of TRUNCATE CASCADE because the Procrastinate
# listener (started by the app lifespan) holds locks that conflict with
# TRUNCATE's ACCESS EXCLUSIVE requirement. DELETE only needs row-level locks.
# The migration user (patentflow) is a superuser, so RLS is bypassed.
_DELETE_SQL = [
    text(f"DELETE FROM {tbl}") for tbl in TABLES_IN_DELETE_ORDER
]


def _wipe_all_delete(engine) -> None:
    """Delete all rows from tenant tables in FK dependency order."""
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '10s'"))
        for stmt in _DELETE_SQL:
            conn.execute(stmt)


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
    """Wipe all tenant tables before and after each test."""
    _wipe_all_delete(admin_engine)
    yield
    _wipe_all_delete(admin_engine)


def seed_firm(
    admin_engine,
    firm_name: str = "Test Firm",
    *,
    with_staff: bool = True,
) -> tuple[Firm, User | None]:
    """Create a firm and optionally a staff user. Returns (firm, staff).

    Uses expire_on_commit=False so the returned objects' attributes are
    accessible after the session closes.
    """
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name=firm_name)
    session.add(firm)
    session.flush()
    staff = None
    if with_staff:
        staff = User(
            firm_id=firm.id,
            email=f"staff@{firm_name.lower().replace(' ', '')}.com",
            password_hash=hash_password("test123456"),
        )
        session.add(staff)
    session.commit()
    session.close()
    return firm, staff


def seed_client_user(admin_engine, firm_id: uuid.UUID, email: str = "client@test.com") -> User:
    """Create a client-role user for portal/auth tests."""
    session = Session(admin_engine, expire_on_commit=False)
    user = User(
        firm_id=firm_id,
        email=email,
        password_hash=hash_password("test123456"),
        role="client",
    )
    session.add(user)
    session.commit()
    session.close()
    return user


def auth_headers(user: User, firm: Firm) -> dict[str, str]:
    """Build Authorization headers for a user/firm pair."""
    return {
        "Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"
    }


def seed_file(
    admin_engine,
    firm_id: uuid.UUID,
    application_no: str,
    filing_date=None,
    ip_type: str = "patent",
    status: str = "draft",
    title: str | None = None,
) -> PatentFile:
    """Create a PatentFile and return it (with id accessible)."""
    session = Session(admin_engine, expire_on_commit=False)
    file = PatentFile(
        firm_id=firm_id,
        application_no=application_no,
        title=title or f"Test {application_no}",
        filing_date=filing_date,
        ip_type=ip_type,
        status=status,
    )
    session.add(file)
    session.commit()
    session.close()
    return file
