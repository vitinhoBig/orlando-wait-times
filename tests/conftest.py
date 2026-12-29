import pytest

from tests.db_support import connect_test_database, reset_database


@pytest.fixture
def db():
    """A connection to an empty test database with the schema applied."""
    with connect_test_database() as conn:
        reset_database(conn)
        yield conn
