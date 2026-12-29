"""Access to the test database. Tests never read DATABASE_URL."""
import os

import psycopg
import pytest

from src.load import apply_schema


def require_test_database(name):
    if not name.endswith("_test"):
        raise RuntimeError(f"refusing to use database {name!r}: its name must end in _test")


def _unavailable(reason):
    """Skip on a developer machine, fail in CI."""
    if os.environ.get("CI"):
        pytest.fail(reason, pytrace=False)
    pytest.skip(reason)


def connect_test_database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        _unavailable("TEST_DATABASE_URL is not set")
    try:
        return psycopg.connect(url, autocommit=True, connect_timeout=5)
    except psycopg.Error as exc:
        # Only the error type: the message can repeat the URL, which holds the password.
        reason = f"cannot connect to the test database ({type(exc).__name__})"
    _unavailable(reason)


def reset_database(conn):
    """Empty the test database. Checks its name before dropping anything."""
    require_test_database(conn.execute("SELECT current_database()").fetchone()[0])
    conn.execute("DROP TABLE IF EXISTS history_states, live_states, entities")
    apply_schema(conn)
