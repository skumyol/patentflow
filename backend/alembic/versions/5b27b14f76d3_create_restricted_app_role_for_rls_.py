"""create restricted app role for RLS enforcement

Revision ID: 5b27b14f76d3
Revises: 025d2e5af9e2
Create Date: 2026-08-02 23:57:06.368957

Postgres superusers (and, per-table, the table owner unless FORCE ROW
LEVEL SECURITY is set) bypass RLS unconditionally. The docker-compose
bootstrap role (`patentflow`, via POSTGRES_USER) is a superuser, so if the
app queried tenant tables through it, every RLS policy from the initial
migration would silently never apply -- confirmed by
tests/integration/test_tenant_isolation.py actually failing against it.

This migration creates a non-superuser role the app connects as instead
(app/core/settings.py's `database_url`), so RLS is actually enforced.
Credentials come from settings.database_url itself (single source of
truth) rather than being hardcoded a second time here.
"""
from collections.abc import Sequence

from sqlalchemy.engine import make_url

from alembic import op
from app.core.settings import settings

# revision identifiers, used by Alembic.
revision: str = '5b27b14f76d3'
down_revision: str | Sequence[str] | None = '025d2e5af9e2'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_app_url = make_url(settings.database_url)
_APP_ROLE = _app_url.username
_APP_PASSWORD = _app_url.password


def upgrade() -> None:
    op.execute(
        f"""
        DO $$
        BEGIN
            -- Creation only. This migration runs once, so it is the wrong
            -- place to keep the password in step with DATABASE_URL on later
            -- deploys -- app/core/provisioning.py does that, every deploy.
            IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '{_APP_ROLE}') THEN
                CREATE ROLE {_APP_ROLE} LOGIN PASSWORD '{_APP_PASSWORD}';
            END IF;
        END
        $$;
        """
    )
    op.execute(f"GRANT USAGE ON SCHEMA public TO {_APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {_APP_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {_APP_ROLE}")
    # So tables created by future migrations are usable without a repeat grant.
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {_APP_ROLE}"
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT USAGE, SELECT ON SEQUENCES TO {_APP_ROLE}"
    )


def downgrade() -> None:
    # The default-privilege grants must come off first: they are catalog
    # entries owned by the granting role that still *reference* the grantee,
    # and DROP ROLE refuses while any reference remains ("privileges for
    # default privileges ... in schema public").
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM {_APP_ROLE}"
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"REVOKE USAGE, SELECT ON SEQUENCES FROM {_APP_ROLE}"
    )
    op.execute(f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {_APP_ROLE}")
    op.execute(f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {_APP_ROLE}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {_APP_ROLE}")
    op.execute(f"DROP ROLE IF EXISTS {_APP_ROLE}")
