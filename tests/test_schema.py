"""The test database guard and the schema."""
import pytest

from src.load import apply_schema
from tests.db_support import connect_test_database, require_test_database, reset_database

UNREACHABLE = "postgresql://someone:hunter2@127.0.0.1:1/orlando_waits_test"


class FakeConnection:
    """Stands in for a connection to the database that holds the real data."""

    def __init__(self, name):
        self.name = name
        self.statements = []

    def execute(self, statement):
        self.statements.append(statement)
        return self

    def fetchone(self):
        return (self.name,)


def test_guard_accepts_only_names_ending_in_test():
    require_test_database("orlando_waits_test")

    for name in ("orlando_waits", "postgres", "test_orlando", "orlando_waits_test_copy"):
        with pytest.raises(RuntimeError, match="_test"):
            require_test_database(name)


def test_real_database_is_refused_before_anything_is_dropped():
    conn = FakeConnection("orlando_waits")

    with pytest.raises(RuntimeError):
        reset_database(conn)

    assert conn.statements == ["SELECT current_database()"]


@pytest.mark.parametrize("url", [None, UNREACHABLE])
@pytest.mark.parametrize(
    "ci, outcome", [("true", pytest.fail.Exception), (None, pytest.skip.Exception)]
)
def test_missing_database_fails_in_ci_and_skips_locally(monkeypatch, url, ci, outcome):
    for name, value in (("TEST_DATABASE_URL", url), ("CI", ci)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)

    with pytest.raises(outcome) as raised:
        connect_test_database()

    assert "hunter2" not in str(raised.value)


def test_schema_can_be_applied_twice(db):
    apply_schema(db)
    apply_schema(db)

    tables = db.execute(
        "SELECT table_name FROM information_schema.tables"
        " WHERE table_schema = 'public' ORDER BY 1"
    ).fetchall()
    assert [name for (name,) in tables] == ["entities", "history_states", "live_states"]
