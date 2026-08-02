from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.settings import settings

# ponytail: sync SQLAlchemy, not async. FastAPI runs sync dependencies in its
# threadpool just fine, and it makes the RLS "SET LOCAL app.firm_id" +
# single-commit-per-request pattern trivial to reason about -- an async
# engine buys nothing here and adds a real class of transaction-scoping bugs
# a junior would not think to check for. Revisit only if request throughput
# actually becomes CPU/connection-pool bound.
engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session]:
    """One session, one transaction, per request. Commits on success so a
    dependency's `SET LOCAL app.firm_id` (see app/security.py) is guaranteed
    to still be in effect for every query the route handler runs -- it's
    all one transaction until this generator resumes and commits."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
