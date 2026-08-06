"""POST /auth/change-password: self-service password rotation (spec 011).

The "stored hash is unchanged on failure" assertions go through the admin
engine (reading users.password_hash directly), not through the route — the
claim is that a failed change is a no-op at the DB level, not just that the
route returned an error. A route that returned 401 but still wrote the hash
would pass a route-only test and fail this one.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import Firm, User
from app.security import create_access_token, hash_password
from tests.conftest import TABLES_IN_DELETE_ORDER, requires_disposable_db

pytestmark = requires_disposable_db

ORIGINAL_PASSWORD = "test123456"
NEW_PASSWORD = "newpass7890"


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


@pytest.fixture
def world(admin_engine):
    """One firm, a staff user and a client user, both with the same password."""
    session = Session(admin_engine, expire_on_commit=False)

    firm = Firm(name="Change-Password Firm")
    session.add(firm)
    session.flush()

    def make_user(email, role):
        user = User(
            firm_id=firm.id,
            email=email,
            password_hash=hash_password(ORIGINAL_PASSWORD),
            role=role,
        )
        session.add(user)
        session.flush()
        return user

    staff = make_user("staff@test.com", "staff")
    client = make_user("client@test.com", "client")
    session.commit()
    session.close()

    return {"firm": firm, "staff": staff, "client": client}


def _auth(user, firm):
    return {
        "Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"
    }


def _login(client, email, password):
    return client.post(
        "/auth/login", json={"email": email, "password": password}
    )


def _stored_hash(admin_engine, user_id):
    with admin_engine.connect() as conn:
        row = conn.execute(
            text("SELECT password_hash FROM users WHERE id = :uid"),
            {"uid": str(user_id)},
        ).first()
    return row.password_hash if row else None


class TestChangePasswordHappyPath:
    def test_staff_can_change_their_own_password(self, client, admin_engine, world):
        response = client.post(
            "/auth/change-password",
            headers=_auth(world["staff"], world["firm"]),
            json={"current_password": ORIGINAL_PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert response.status_code == 204

        # Old password no longer works, new one does.
        assert (
            _login(client, "staff@test.com", ORIGINAL_PASSWORD).status_code == 401
        )
        login_with_new = _login(client, "staff@test.com", NEW_PASSWORD)
        assert login_with_new.status_code == 200

    def test_client_can_change_their_own_password(self, client, admin_engine, world):
        """The route is not staff-gated — clients rotate their own password,
        which is the whole point of spec 011 (staff set initial, client
        rotates)."""
        response = client.post(
            "/auth/change-password",
            headers=_auth(world["client"], world["firm"]),
            json={"current_password": ORIGINAL_PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert response.status_code == 204

        assert _login(client, "client@test.com", NEW_PASSWORD).status_code == 200
        assert _login(client, "client@test.com", ORIGINAL_PASSWORD).status_code == 401

    def test_other_user_password_is_unchanged(self, client, admin_engine, world):
        """Changing one user's password does not touch anyone else's."""
        client.post(
            "/auth/change-password",
            headers=_auth(world["staff"], world["firm"]),
            json={"current_password": ORIGINAL_PASSWORD, "new_password": NEW_PASSWORD},
        )
        # The client's password is still the original.
        assert _login(client, "client@test.com", ORIGINAL_PASSWORD).status_code == 200


class TestChangePasswordFailures:
    def test_wrong_current_password_is_401_and_does_not_rotate(
        self, client, admin_engine, world
    ):
        hash_before = _stored_hash(admin_engine, world["staff"].id)

        response = client.post(
            "/auth/change-password",
            headers=_auth(world["staff"], world["firm"]),
            json={"current_password": "completely wrong", "new_password": NEW_PASSWORD},
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "E-posta veya şifre hatalı."

        # The hash is byte-for-byte unchanged.
        assert _stored_hash(admin_engine, world["staff"].id) == hash_before
        # The original password still works.
        assert _login(client, "staff@test.com", ORIGINAL_PASSWORD).status_code == 200

    def test_same_password_is_400_and_does_not_rotate(
        self, client, admin_engine, world
    ):
        hash_before = _stored_hash(admin_engine, world["staff"].id)

        response = client.post(
            "/auth/change-password",
            headers=_auth(world["staff"], world["firm"]),
            json={
                "current_password": ORIGINAL_PASSWORD,
                "new_password": ORIGINAL_PASSWORD,
            },
        )
        assert response.status_code == 400
        assert response.json()["detail"] == "Yeni şifre mevcut şifreyle aynı olamaz."

        assert _stored_hash(admin_engine, world["staff"].id) == hash_before
        assert _login(client, "staff@test.com", ORIGINAL_PASSWORD).status_code == 200

    def test_no_token_is_401(self, client, world):
        response = client.post(
            "/auth/change-password",
            json={"current_password": ORIGINAL_PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert response.status_code == 401
