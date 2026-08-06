"""Deploy-time provisioning of the restricted app role.

The role itself is created by the migration that introduced it, but a
migration runs exactly once. Rotating the password in `DATABASE_URL` on an
already-migrated database therefore leaves the role on its old password, and
the failure shape is nasty: the app starts fine, serves /health and the SPA,
and then 500s on the first query with `password authentication failed`.

Role credentials are deployment configuration, not schema, so syncing them
belongs in the deploy path where it runs every time. Run after
`alembic upgrade head` (the role and its grants must already exist):

    uv run python -m app.core.provisioning
"""

import sys

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

from app.core.settings import settings


def ensure_app_role() -> str:
    """Make the app role's password match `DATABASE_URL`. Idempotent, and
    a no-op in the normal case where they already agree."""
    app_url = make_url(settings.database_url)
    role, password = app_url.username, app_url.password
    if not role or not password:
        raise ValueError(f"DATABASE_URL must carry a username and password, got {role!r}")

    # The superuser connection -- only it can ALTER another role. `str(url)`
    # would render the password as `***`; SQLAlchemy only emits the real one
    # when asked explicitly.
    admin_url = make_url(settings.migration_database_url).set(drivername="postgresql")
    with psycopg.connect(
        admin_url.render_as_string(hide_password=False), autocommit=True
    ) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = %s", (role,)
        ).fetchone()
        if not exists:
            raise RuntimeError(
                f"Role {role!r} does not exist. Run `alembic upgrade head` first -- "
                "it creates the role and grants it table access."
            )
        # Postgres does not accept bind parameters in utility statements like
        # ALTER ROLE, so both values have to be composed into the SQL text.
        # sql.Identifier and sql.Literal do the quoting and escaping -- never
        # build this with an f-string.
        conn.execute(
            sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                sql.Identifier(role), sql.Literal(password)
            )
        )
    return role


def ensure_procrastinate_schema() -> bool:
    """Apply Procrastinate's schema if it isn't there yet. Returns True if it
    was applied, False if it already existed.

    `apply_schema()` is a plain CREATE script with no IF NOT EXISTS, so calling
    it on an already-provisioned database raises DuplicateObject. Both run
    scripts call it unconditionally under `set -e`, which meant every run after
    the first aborted the whole startup -- the stack only ever came up against
    a virgin database."""
    from app.tasks import procrastinate_app

    with psycopg.connect(settings.procrastinate_database_url) as conn:
        already_applied = (
            conn.execute("SELECT to_regclass('procrastinate_jobs')").fetchone()[0]
            is not None
        )
    if already_applied:
        return False

    procrastinate_app.open()
    try:
        procrastinate_app.schema_manager.apply_schema()
    finally:
        procrastinate_app.close()
    return True


if __name__ == "__main__":
    try:
        print(f"App role {ensure_app_role()!r} password synced with DATABASE_URL.")
        applied = ensure_procrastinate_schema()
        print(
            "Procrastinate schema applied."
            if applied
            else "Procrastinate schema already present."
        )
    except (RuntimeError, ValueError) as exc:
        sys.exit(f"Provisioning failed: {exc}")
