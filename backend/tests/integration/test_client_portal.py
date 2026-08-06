"""Client portal access model (spec 010 / ADR-0007).

The cross-*client* cases matter more than the cross-firm ones here: two
clients of the same firm share a `firm_id`, so ADR-0004's policy does nothing
to separate them. A test seeding a single client would pass whether or not
the new clause worked at all.

Several assertions deliberately go through the RLS-restricted engine rather
than through routes. A route test only proves the route; the claim ADR-0007
makes is that the *database* refuses, so that a future endpoint written by
someone who has not read this file is safe by default.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import AIDraft, Deadline, Document, Firm, PatentFile, User
from app.security import create_access_token, hash_password
from tests.conftest import TABLES_IN_DELETE_ORDER, requires_disposable_db

pytestmark = requires_disposable_db


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_engine():
    return create_engine(settings.migration_database_url, pool_pre_ping=True)


@pytest.fixture
def app_engine():
    """The restricted role the app really uses -- RLS is inert for the
    superuser, so assertions about policies must go through this one."""
    return create_engine(settings.database_url, pool_pre_ping=True)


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
    """One firm: staff, two clients, a file each, plus a document and a draft
    on client A's file."""
    session = Session(admin_engine, expire_on_commit=False)

    firm = Firm(name="Portal Firm")
    session.add(firm)
    session.flush()

    def make_user(email, role):
        user = User(
            firm_id=firm.id,
            email=email,
            password_hash=hash_password("test123456"),
            role=role,
        )
        session.add(user)
        session.flush()
        return user

    staff = make_user("staff@test.com", "staff")
    client_a = make_user("a@client.test", "client")
    client_b = make_user("b@client.test", "client")

    def make_file(app_no, owner):
        f = PatentFile(
            firm_id=firm.id,
            application_no=app_no,
            title=f"{app_no} başvurusu",
            client_user_id=owner.id if owner else None,
        )
        session.add(f)
        session.flush()
        return f

    file_a = make_file("2024/0001", client_a)
    file_b = make_file("2024/0002", client_b)
    file_unassigned = make_file("2024/0003", None)

    session.add(
        Deadline(
            id=uuid.uuid4(),
            firm_id=firm.id,
            file_id=file_a.id,
            deadline_type="itiraz",
            due_date="2026-09-01",
            status="pending",
        )
    )
    session.add(
        Deadline(
            id=uuid.uuid4(),
            firm_id=firm.id,
            file_id=file_b.id,
            deadline_type="cevap",
            due_date="2026-09-02",
            status="pending",
        )
    )
    session.add(
        Document(
            firm_id=firm.id,
            file_id=file_a.id,
            document_type="official_letter",
            original_filename="gizli_yazi.pdf",
            storage_key="x/gizli_yazi.pdf",
            processed_status="processed",
            ocr_text="Gizli resmî yazı içeriği",
        )
    )
    session.add(
        AIDraft(
            firm_id=firm.id,
            file_id=file_a.id,
            template_name="itiraz",
            output_text="İncelenmemiş taslak metni",
            status="ready",
        )
    )
    session.commit()
    session.close()

    return {
        "firm": firm,
        "staff": staff,
        "client_a": client_a,
        "client_b": client_b,
        "file_a": file_a,
        "file_b": file_b,
        "file_unassigned": file_unassigned,
    }


def _auth(user, firm):
    return {
        "Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"
    }


def _as_client_session(engine, firm_id, client_user_id):
    """A session with both scopes set, exactly as get_current_user leaves it."""
    session = Session(engine)
    session.execute(
        text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_id)}
    )
    session.execute(
        text("SELECT set_config('app.client_user_id', :cid, true)"),
        {"cid": str(client_user_id)},
    )
    return session


class TestClientReadScope:
    def test_client_sees_only_their_own_files(self, client, world):
        body = client.get(
            "/portal/files", headers=_auth(world["client_a"], world["firm"])
        ).json()
        assert [f["application_no"] for f in body] == ["2024/0001"]
        # Neither the other client's file nor the unassigned one.
        assert "2024/0002" not in str(body)
        assert "2024/0003" not in str(body)

    def test_client_sees_only_their_own_deadlines(self, client, world):
        body = client.get(
            "/portal/files", headers=_auth(world["client_a"], world["firm"])
        ).json()
        types = [d["deadline_type"] for f in body for d in f["deadlines"]]
        assert types == ["itiraz"]

    def test_generic_file_and_deadline_routes_are_client_scoped(self, client, world):
        """The shared staff endpoints narrow too — the policy does it, so
        every route inherits it rather than each one remembering."""
        headers = _auth(world["client_a"], world["firm"])
        files = client.get("/files", headers=headers).json()
        assert [f["application_no"] for f in files] == ["2024/0001"]

        deadlines = client.get("/deadlines", headers=headers).json()
        assert [d["deadline_type"] for d in deadlines] == ["itiraz"]

    def test_staff_access_is_unchanged(self, client, world):
        """Dimension one must not regress: staff still see the whole firm."""
        headers = _auth(world["staff"], world["firm"])
        files = client.get("/files", headers=headers).json()
        assert {f["application_no"] for f in files} == {
            "2024/0001",
            "2024/0002",
            "2024/0003",
        }
        assert len(client.get("/deadlines", headers=headers).json()) == 2


class TestClientCannotReachWorkProduct:
    """These go to the database directly. The claim is that the policy denies
    them, not merely that no route exposes them today."""

    def test_documents_are_invisible_at_the_database(self, app_engine, world):
        session = _as_client_session(
            app_engine, world["firm"].id, world["client_a"].id
        )
        # The document belongs to this client's own file, and they still get
        # nothing: official correspondence is staff-only outright.
        assert session.query(Document).all() == []
        session.close()

    def test_ai_drafts_are_invisible_at_the_database(self, app_engine, world):
        session = _as_client_session(
            app_engine, world["firm"].id, world["client_a"].id
        )
        assert session.query(AIDraft).all() == []
        session.close()

    def test_staff_session_still_sees_documents_and_drafts(self, app_engine, world):
        """The blanket denial must be conditional on being a client, not on
        the policy being broken for everyone."""
        session = Session(app_engine)
        session.execute(
            text("SELECT set_config('app.firm_id', :fid, true)"),
            {"fid": str(world["firm"].id)},
        )
        assert len(session.query(Document).all()) == 1
        assert len(session.query(AIDraft).all()) == 1
        session.close()

    def test_client_cannot_read_drafts_through_the_route(self, client, world):
        response = client.get(
            f"/files/{world['file_a'].id}/drafts",
            headers=_auth(world["client_a"], world["firm"]),
        )
        assert response.status_code == 403


class TestPortalIsReadOnly:
    @pytest.mark.parametrize(
        "method,path,kwargs",
        [
            ("post", "/files", {"json": {"application_no": "2024/9999"}}),
            ("post", "/clients", {"json": {"email": "x@y.test", "password": "pw12345678"}}),
        ],
    )
    def test_client_cannot_mutate(self, client, world, method, path, kwargs):
        response = getattr(client, method)(
            path, headers=_auth(world["client_a"], world["firm"]), **kwargs
        )
        assert response.status_code == 403, response.text

    def test_client_cannot_upload_a_document(self, client, world):
        response = client.post(
            f"/files/{world['file_a'].id}/documents",
            headers=_auth(world["client_a"], world["firm"]),
            files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")},
        )
        assert response.status_code == 403

    def test_client_cannot_request_a_draft(self, client, world):
        response = client.post(
            f"/files/{world['file_a'].id}/drafts",
            headers=_auth(world["client_a"], world["firm"]),
            json={"template_name": "itiraz", "params": {}},
        )
        assert response.status_code == 403

    def test_staff_cannot_use_the_portal_endpoint(self, client, world):
        """Staff have no client scope set, so an unguarded /portal/files would
        hand them the entire firm under a client-shaped schema."""
        response = client.get(
            "/portal/files", headers=_auth(world["staff"], world["firm"])
        )
        assert response.status_code == 403


class TestClientAssignment:
    def test_staff_can_assign_and_clear_a_client(self, client, world):
        headers = _auth(world["staff"], world["firm"])
        file_id = world["file_unassigned"].id

        assigned = client.patch(
            f"/files/{file_id}/client",
            headers=headers,
            json={"client_user_id": str(world["client_b"].id)},
        )
        assert assigned.status_code == 200, assigned.text

        seen = client.get(
            "/portal/files", headers=_auth(world["client_b"], world["firm"])
        ).json()
        assert "2024/0003" in [f["application_no"] for f in seen]

        cleared = client.patch(
            f"/files/{file_id}/client", headers=headers, json={"client_user_id": None}
        )
        assert cleared.status_code == 200
        seen_after = client.get(
            "/portal/files", headers=_auth(world["client_b"], world["firm"])
        ).json()
        assert "2024/0003" not in [f["application_no"] for f in seen_after]

    def test_a_staff_user_cannot_be_assigned_as_client(self, client, world):
        """Otherwise a colleague's account silently gains client-shaped access
        to a file, and the role check on every other route stops matching
        reality."""
        response = client.patch(
            f"/files/{world['file_unassigned'].id}/client",
            headers=_auth(world["staff"], world["firm"]),
            json={"client_user_id": str(world["staff"].id)},
        )
        assert response.status_code == 422

    def test_clients_endpoint_lists_only_clients(self, client, world):
        body = client.get("/clients", headers=_auth(world["staff"], world["firm"])).json()
        assert {c["email"] for c in body} == {"a@client.test", "b@client.test"}
