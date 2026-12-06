import pytest
from sqlalchemy import create_engine, text

from app.database.connection import engine


def test_application_engine_uses_in_memory_sqlite():
    assert engine.url.get_backend_name() == "sqlite"
    assert engine.url.database in (None, "", ":memory:")


def test_guard_blocks_postgresql_connections():
    # Port 1 on localhost: nothing listens there, and the guard must
    # refuse before any connection attempt is made.
    postgres_engine = create_engine(
        "postgresql+psycopg://guard:guard@127.0.0.1:1/guard"
    )

    try:
        with pytest.raises(RuntimeError, match="Blocked a test connection"):
            with postgres_engine.connect() as connection:
                connection.execute(text("SELECT 1"))
    finally:
        postgres_engine.dispose()
