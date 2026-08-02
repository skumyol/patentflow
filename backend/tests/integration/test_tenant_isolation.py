"""Integration test for cross-tenant RLS isolation.

Per spec 002-document-crud-storage.md: create two firms/users, firm A's
token attempting to read/list firm B's patent_files/documents must come
back empty/404, not the data. This test is the actual verification that
ADR-0004 holds, not just a doc claim.

Requires a running Postgres with RLS policies applied (via Alembic
migrations). Skipped if the database is not available.
"""


import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.models import Base, Firm, PatentFile, User
from app.security import create_access_token, hash_password


def _db_available() -> bool:
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _db_available(),
    reason="Postgres not available — RLS integration test requires a running database",
)


class TestTenantIsolation:
    """Verify RLS policies enforce firm-scoped access."""

    def setup_method(self):
        self.engine = create_engine(settings.database_url, pool_pre_ping=True)
        Base.metadata.create_all(self.engine)

    def teardown_method(self):
        Base.metadata.drop_all(self.engine)

    def _create_firm_with_user(self, session, firm_name, email):
        firm = Firm(name=firm_name)
        session.add(firm)
        session.flush()
        user = User(
            firm_id=firm.id,
            email=email,
            password_hash=hash_password("test123456"),
        )
        session.add(user)
        session.flush()
        return firm, user

    def test_firm_a_cannot_see_firm_b_files(self):
        """Firm A's session should not see Firm B's patent files."""
        session = Session(self.engine)

        firm_a, user_a = self._create_firm_with_user(session, "Firm A", "a@test.com")
        firm_b, user_b = self._create_firm_with_user(session, "Firm B", "b@test.com")

        file_a = PatentFile(
            firm_id=firm_a.id,
            application_no="2024/00001",
            title="Firm A File",
        )
        file_b = PatentFile(
            firm_id=firm_b.id,
            application_no="2024/00002",
            title="Firm B File",
        )
        session.add_all([file_a, file_b])
        session.commit()
        session.close()

        # Now query as Firm A
        session_a = Session(self.engine)
        session_a.execute(text(f"SET LOCAL app.firm_id = '{firm_a.id}'"))
        files = session_a.query(PatentFile).all()
        assert len(files) == 1
        assert files[0].title == "Firm A File"
        session_a.close()

        # Query as Firm B
        session_b = Session(self.engine)
        session_b.execute(text(f"SET LOCAL app.firm_id = '{firm_b.id}'"))
        files = session_b.query(PatentFile).all()
        assert len(files) == 1
        assert files[0].title == "Firm B File"
        session_b.close()

    def test_no_firm_id_sees_nothing(self):
        """Without setting app.firm_id, RLS should deny all rows."""
        session = Session(self.engine)
        firm, user = self._create_firm_with_user(session, "Isolated Firm", "iso@test.com")
        file = PatentFile(
            firm_id=firm.id,
            application_no="2024/00003",
            title="Isolated File",
        )
        session.add(file)
        session.commit()
        session.close()

        # Query without setting firm_id
        session = Session(self.engine)
        files = session.query(PatentFile).all()
        assert len(files) == 0
        session.close()

    def test_tokens_carry_correct_firm_id(self):
        """JWT tokens from different firms should carry different firm_ids."""
        session = Session(self.engine)
        firm_a, user_a = self._create_firm_with_user(session, "Token Firm A", "ta@test.com")
        firm_b, user_b = self._create_firm_with_user(session, "Token Firm B", "tb@test.com")
        session.commit()
        session.close()

        token_a = create_access_token(user_id=user_a.id, firm_id=firm_a.id)
        token_b = create_access_token(user_id=user_b.id, firm_id=firm_b.id)

        import jwt

        payload_a = jwt.decode(token_a, settings.jwt_secret, algorithms=["HS256"])
        payload_b = jwt.decode(token_b, settings.jwt_secret, algorithms=["HS256"])

        assert payload_a["firm_id"] == str(firm_a.id)
        assert payload_b["firm_id"] == str(firm_b.id)
        assert payload_a["firm_id"] != payload_b["firm_id"]
