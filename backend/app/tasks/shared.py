import logging
import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import engine

logger = logging.getLogger(__name__)


_SET_FIRM_ID = text("SELECT set_config('app.firm_id', :fid, true)")


def _get_worker_session(firm_id: uuid.UUID) -> Session:
    """Create a session for a background task and set app.firm_id
    for RLS before any query runs (ADR-0004). Reuses the app's shared
    engine/pool -- creating a fresh engine per task call (as this used to)
    leaks a connection pool every single invocation."""
    session = Session(engine)
    session.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
    return session
