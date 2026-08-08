"""Shared fixtures for integration tests.

Provides a function-scoped TestClient and admin_engine to all integration
test files, eliminating duplicate fixture definitions. The client is
function-scoped (not session-scoped) because the Procrastinate listener
holds database locks that conflict with wipe_all TRUNCATE between tests.
Starting/stopping the client per test is ~1s overhead but guarantees
clean isolation.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.core.settings import settings
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_engine():
    return create_engine(settings.migration_database_url, pool_pre_ping=True)
