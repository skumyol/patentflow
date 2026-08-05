"""The deploy-time role sync. Regression cover for a failure that got all
the way through a production rehearsal: a rotated DATABASE_URL password left
the role untouched, so the app booted green (health and SPA both 200) and
only failed on its first database query."""

import psycopg
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.provisioning import ensure_app_role
from app.core.settings import settings

DEV_DATABASE_URL = settings.database_url


def _can_connect(url: str) -> bool:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
    finally:
        engine.dispose()


@pytest.fixture(autouse=True)
def restore_dev_password():
    """Whatever the test rotates to, put the dev credentials back -- otherwise
    a failing test leaves the developer's local app unable to log in."""
    yield
    settings.database_url = DEV_DATABASE_URL
    ensure_app_role()


def test_rotated_password_is_applied_to_the_role():
    rotated = make_url(DEV_DATABASE_URL).set(password="rotated-pw-for-test")
    rotated_url = rotated.render_as_string(hide_password=False)

    assert not _can_connect(rotated_url), "new password should not work yet"

    settings.database_url = rotated_url
    ensure_app_role()

    assert _can_connect(rotated_url), "ensure_app_role should have applied it"


def test_is_idempotent():
    ensure_app_role()
    ensure_app_role()
    assert _can_connect(DEV_DATABASE_URL)


def test_password_with_sql_metacharacters_is_escaped():
    """The password goes into ALTER ROLE as a literal, not a bind parameter
    (Postgres rejects parameters in utility statements), so quoting is the
    only thing standing between a password and SQL injection."""
    nasty = make_url(DEV_DATABASE_URL).set(password="o'brien';DROP TABLE users;--")
    nasty_url = nasty.render_as_string(hide_password=False)

    settings.database_url = nasty_url
    ensure_app_role()

    assert _can_connect(nasty_url)
    # The injected statement must not have run.
    admin = make_url(settings.migration_database_url).set(drivername="postgresql")
    with psycopg.connect(admin.render_as_string(hide_password=False)) as conn:
        assert conn.execute("SELECT to_regclass('public.users')").fetchone()[0] is not None


def test_missing_role_reports_what_to_do():
    settings.database_url = make_url(DEV_DATABASE_URL).set(
        username="no_such_role"
    ).render_as_string(hide_password=False)
    with pytest.raises(RuntimeError, match="alembic upgrade head"):
        ensure_app_role()
