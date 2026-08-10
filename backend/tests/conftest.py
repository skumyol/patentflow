"""Pytest configuration — makes `app` importable, and guards the one thing in
this suite that can destroy real data."""
import os
import sys
from pathlib import Path

# Signal to app.main that we're in test mode — skip the Procrastinate listener
# and PG notification listener that hold database connections and conflict
# with the test fixture's wipe between tests.
os.environ.setdefault("PATENTFLOW_TESTING", "1")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app.core.settings import settings  # noqa: E402

# Kept for backwards compatibility — older test files import it. New code
# should call wipe_all() instead, which uses TRUNCATE CASCADE and is not
# subject to RLS or FK ordering issues.
TABLES_IN_DELETE_ORDER = (
    "audit_events",   # references users/patent_files/documents/deadlines/ai_drafts
    "emails",         # references firms only, but deleted after audit_events for ordering safety
    "etebs_downloads",  # references firms only (ADR-0012)
    "sms_messages",   # references firms only (ADR-0016)
    "firm_smtp_settings",  # references firms only (ADR-0015)
    "firm_sms_settings",   # references firms only (ADR-0016)
    "marksoft_matters",    # references firms only (ADR-0010 / spec 026)
    "deadline_rule_configs",  # references firms only (spec 029)
    "annuity_payments",  # references firms/patent_files (spec 030)
    "epats_checklist_items",  # references firms/epats_checklists (spec 031)
    "epats_checklists",  # references firms/patent_files (spec 031)
    "prior_art_results",  # references firms/prior_art_searches (spec 033)
    "prior_art_searches",  # references firms/patent_files (spec 033)
    "classification_suggestions",  # references firms/patent_files (spec 034)
    "claim_comparison_elements",  # references firms/claim_comparisons (spec 035)
    "claim_comparisons",  # references firms/patent_files/documents (spec 035)
    "patent_corpus",  # global, no FKs (spec 033)
    "fee_schedule_entries",  # global, no FKs (spec 030)
    "user_feedback",
    "ai_drafts",
    "deadlines",
    "documents",
    "patent_files",
    "users",
    "firms",
)

# Single TRUNCATE with CASCADE handles all FK constraints and bypasses RLS
# (TRUNCATE is not subject to row-level security). This replaces the old
# per-table DELETE FROM loop which could fail silently when FORCE RLS
# prevented the migration user from deleting rows, leaving leftover data
# that caused UniqueViolation errors in subsequent tests.
_TRUNCATE_SQL = text(
    "TRUNCATE TABLE "
    + ", ".join(TABLES_IN_DELETE_ORDER)
    + " CASCADE"
)


def wipe_all(engine) -> None:
    """Wipe all tenant tables. Uses TRUNCATE CASCADE for reliability.

    lock_timeout: a test that fails mid-way can leak an open transaction
    holding locks (e.g. an unclosed Session that called set_config).
    TRUNCATE needs ACCESS EXCLUSIVE and would otherwise wait forever —
    the run hangs with the real failure never reported. Error out after
    10s instead."""
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '10s'"))
        conn.execute(_TRUNCATE_SQL)


def _db_available() -> bool:
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def _wipe_allowed() -> bool:
    """The destructive integration tests `DELETE FROM` every tenant table in
    whatever database DATABASE_URL points at. That default is the local dev
    database, so running `pytest` after `run_dev.sh` silently destroys the
    developer's data -- and the symptom is a login that stops working, which
    reads as an auth bug rather than a wipe. Nothing about the tests announces
    that, so the opt-in has to.

    CI sets CI=true and runs against a throwaway service container, so it stays
    green; the workflow also sets the explicit flag so the intent is visible
    where someone would go looking for it."""
    return (
        os.environ.get("PATENTFLOW_ALLOW_DB_WIPE") == "1"
        or os.environ.get("CI", "").lower() == "true"
    )


_DB_UP = _db_available()

# Applied as `pytestmark` by each destructive integration module.
requires_disposable_db = pytest.mark.skipif(
    not (_DB_UP and _wipe_allowed()),
    reason=(
        "needs a disposable Postgres: this test DELETEs every tenant table. "
        "Point DATABASE_URL at a throwaway database and set "
        "PATENTFLOW_ALLOW_DB_WIPE=1 to run it."
        if _DB_UP
        else "Postgres not available — RLS integration test requires a running database"
    ),
)
