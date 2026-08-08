"""Integration test for cross-tenant RLS isolation.

Per spec 002-document-crud-storage.md: create two firms/users, firm A's
token attempting to read/list firm B's patent_files/documents must come
back empty/404, not the data. This test is the actual verification that
ADR-0004 holds, not just a doc claim.

Requires a running Postgres with RLS policies applied (via Alembic
migrations). Skipped if the database is not available.
"""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.models import Firm, PatentFile, User
from app.security import create_access_token, hash_password
from tests.conftest import requires_disposable_db, wipe_all

# This module wipes every tenant table -- see the guard in tests/conftest.py.
pytestmark = requires_disposable_db


class TestTenantIsolation:
    """Verify RLS policies enforce firm-scoped access."""

    def setup_method(self):
        # RLS-under-test queries go through the same restricted app role
        # the real app uses (settings.database_url) -- this is the whole
        # point: if the test connected as the migration/superuser role
        # instead, RLS would silently not apply and the test would prove
        # nothing (this exact mistake shipped once already -- see ADR-0004).
        self.engine = create_engine(settings.database_url, pool_pre_ping=True)
        # Seeding fixtures (two firms + their users in one go) and cleanup
        # between tests both need to bypass RLS -- seeding writes rows for
        # multiple tenants before any single app.firm_id makes sense, and
        # cleanup must see/delete every firm's rows regardless of
        # app.firm_id. That's an administrative operation, same as a real
        # admin/seed script would need -- the superuser/migration role is
        # the right tool for it, same as it's the wrong tool for the
        # actual RLS-under-test queries below. (Metadata create_all/drop_all
        # was tried here first and rejected: it doesn't know about RLS
        # policies, which are raw SQL from the Alembic migration, so
        # recreating tables that way silently drops the policies.)
        self.admin_engine = create_engine(
            settings.migration_database_url, pool_pre_ping=True
        )
        self._clean_tables()

    def teardown_method(self):
        self._clean_tables()

    def _clean_tables(self):
        wipe_all(self.admin_engine)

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
        # Seed via the admin engine: this single session creates data for
        # two different firms before either has an app.firm_id -- exactly
        # the cross-tenant write the app itself must never do, but a
        # legitimate thing for a seed/admin script.
        # expire_on_commit=False: this test reads attributes (firm_a.id)
        # after commit -- without it, SQLAlchemy expires them on commit and
        # they'd need an active session to refresh, which we've closed.
        session = Session(self.admin_engine, expire_on_commit=False)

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

        # Now query as Firm A -- through the restricted app role, which is
        # what actually proves RLS enforcement.
        session_a = Session(self.engine, expire_on_commit=False)
        session_a.execute(
            text("SELECT set_config('app.firm_id', :fid, true)"),
            {"fid": str(firm_a.id)},
        )
        files = session_a.query(PatentFile).all()
        assert len(files) == 1
        assert files[0].title == "Firm A File"
        session_a.close()

        # Query as Firm B
        session_b = Session(self.engine, expire_on_commit=False)
        session_b.execute(
            text("SELECT set_config('app.firm_id', :fid, true)"),
            {"fid": str(firm_b.id)},
        )
        files = session_b.query(PatentFile).all()
        assert len(files) == 1
        assert files[0].title == "Firm B File"
        session_b.close()

    def test_etebs_downloads_ledger_is_firm_scoped(self):
        """The ADR-0012 ETEBS ledger table must obey the same RLS
        isolation as every other tenant-scoped table."""
        from app.models import EtebsDownload

        session = Session(self.admin_engine, expire_on_commit=False)
        firm_a, _ = self._create_firm_with_user(session, "Ledger Firm A", "la@test.com")
        firm_b, _ = self._create_firm_with_user(session, "Ledger Firm B", "lb@test.com")
        session.add_all(
            [
                EtebsDownload(
                    firm_id=firm_a.id,
                    evrak_no="EVR-A",
                    dosya_no="2024/00001",
                    status="downloaded",
                ),
                EtebsDownload(
                    firm_id=firm_b.id,
                    evrak_no="EVR-B",
                    dosya_no="2024/00002",
                    status="downloaded",
                ),
            ]
        )
        session.commit()
        session.close()

        session_a = Session(self.engine, expire_on_commit=False)
        session_a.execute(
            text("SELECT set_config('app.firm_id', :fid, true)"),
            {"fid": str(firm_a.id)},
        )
        rows = session_a.query(EtebsDownload).all()
        assert [r.evrak_no for r in rows] == ["EVR-A"]
        session_a.close()

        # Cross-firm write must be rejected by the INSERT policy's CHECK
        # (Postgres 42501 insufficient_privilege → ProgrammingError).
        import pytest
        from sqlalchemy.exc import ProgrammingError

        session_a = Session(self.engine, expire_on_commit=False)
        session_a.execute(
            text("SELECT set_config('app.firm_id', :fid, true)"),
            {"fid": str(firm_a.id)},
        )
        session_a.add(
            EtebsDownload(
                firm_id=firm_b.id,
                evrak_no="EVR-X",
                dosya_no="2024/00009",
                status="downloaded",
            )
        )
        with pytest.raises(ProgrammingError):
            session_a.commit()
        session_a.close()

    def test_no_firm_id_sees_nothing(self):
        """Without setting app.firm_id, RLS should deny all rows."""
        session = Session(self.admin_engine, expire_on_commit=False)
        firm, user = self._create_firm_with_user(
            session, "Isolated Firm", "iso@test.com"
        )
        file = PatentFile(
            firm_id=firm.id,
            application_no="2024/00003",
            title="Isolated File",
        )
        session.add(file)
        session.commit()
        session.close()

        # Query without setting firm_id -- through the restricted app role.
        session = Session(self.engine)
        files = session.query(PatentFile).all()
        assert len(files) == 0
        session.close()

    def test_tokens_carry_correct_firm_id(self):
        """JWT tokens from different firms should carry different firm_ids."""
        session = Session(self.admin_engine, expire_on_commit=False)
        firm_a, user_a = self._create_firm_with_user(
            session, "Token Firm A", "ta@test.com"
        )
        firm_b, user_b = self._create_firm_with_user(
            session, "Token Firm B", "tb@test.com"
        )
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
