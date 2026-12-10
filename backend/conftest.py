"""Test-suite database safety guard.

pytest loads this file before it imports any test module, so the
settings below are in place before ``app.database.connection`` builds
its engine.

1. ``DATABASE_URL`` is forced to an in-memory SQLite database.
   ``load_dotenv()`` never overrides a variable that is already set,
   so the PostgreSQL URL in ``.env`` is never used during tests.
2. Local scripts named ``test_*.py`` that are not tests are never
   collected (two of them write to the configured database on import).
3. Any attempt to open a connection to a database other than SQLite
   raises ``RuntimeError`` before a network connection is made.
4. The session aborts if the application engine is not SQLite.

Keep this file free of application imports at module level.
"""

import os

from sqlalchemy import event
from sqlalchemy.engine import Engine


os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault(
    "SECRET_KEY",
    "pytest-only-secret-key-not-for-production"
)


# Local scripts that match test_*.py but are not tests.
collect_ignore = [
    "test_database.py",     # writes to the configured database on import
    "test_users.py",        # writes to the configured database on import
    "test_edge_cases.py",   # print script, no test functions
    "test_file_limits.py",  # print script, no test functions
]


ALLOWED_TEST_DATABASE_BACKENDS = {"sqlite"}


@event.listens_for(Engine, "do_connect")
def _block_non_test_database_connections(
    dialect,
    conn_rec,
    cargs,
    cparams
):
    if dialect.name not in ALLOWED_TEST_DATABASE_BACKENDS:
        raise RuntimeError(
            "Blocked a test connection to a "
            f"'{dialect.name}' database. Tests may only use "
            "in-memory SQLite."
        )


def pytest_sessionstart(session):
    from app.database.connection import engine

    backend = engine.url.get_backend_name()

    if backend not in ALLOWED_TEST_DATABASE_BACKENDS:
        raise RuntimeError(
            "Refusing to run tests: the application engine points to "
            f"'{backend}', not an in-memory SQLite database."
        )


import pytest


@pytest.fixture(autouse=True)
def _reset_login_rate_limiter():
    """Keep rate-limit counters from leaking between tests."""
    from app.api.auth import login_limiter
    from app.services.live_ingestion_service import batch_limiter

    login_limiter.reset()
    batch_limiter.reset()
    yield
    login_limiter.reset()
    batch_limiter.reset()
