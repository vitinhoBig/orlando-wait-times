"""Load: write transformed rows to PostgreSQL.

Every write is an upsert on the table's primary key, so loading the same file again changes
nothing. Needs PostgreSQL 18 or later (RETURNING old).
"""
from dataclasses import dataclass, fields
from pathlib import Path

from psycopg.types.json import Jsonb

from src.transform import Entity, HistoryState, LiveState

SCHEMA = Path(__file__).with_name("schema.sql")
JSON_COLUMNS = {"queue", "showtimes", "operating_hours"}


def _columns(row_class):
    """Table columns have the same names as the dataclass fields."""
    return [field.name for field in fields(row_class)]


def _upsert(table, row_class, key, condition=None):
    columns = _columns(row_class)
    values = [name for name in columns if name not in key]
    updates = ", ".join(f"{name} = EXCLUDED.{name}" for name in values)
    stored = ", ".join(f"t.{name}" for name in values)
    incoming = ", ".join(f"EXCLUDED.{name}" for name in values)
    where = f"({stored}) IS DISTINCT FROM ({incoming})"
    if condition:
        where = f"{where} AND {condition}"
    return (
        f"INSERT INTO {table} AS t ({', '.join(columns)})"
        f" VALUES ({', '.join(['%s'] * len(columns))})"
        f" ON CONFLICT ({', '.join(key)}) DO UPDATE SET {updates}"
        f" WHERE {where}"
        # No row comes back when nothing changed.
        f" RETURNING old.{key[0]} IS NULL"
    )


# An older file must not bring back an old name.
ENTITY_SQL = _upsert("entities", Entity, ("entity_id",), "EXCLUDED.seen_at >= t.seen_at")
# An opening is only carried-over state, so it never replaces a recorded event.
HISTORY_SQL = _upsert(
    "history_states",
    HistoryState,
    ("entity_id", "valid_from"),
    "NOT (t.record_type = 'event' AND EXCLUDED.record_type = 'opening')",
)
LIVE_SQL = _upsert("live_states", LiveState, ("entity_id", "collected_at"))


@dataclass(frozen=True)
class LoadCounts:
    """State rows written. Rows that were already there unchanged are in neither count."""

    inserted: int
    updated: int


def apply_schema(conn):
    conn.execute(SCHEMA.read_text())


def _values(row, columns):
    result = []
    for name in columns:
        value = getattr(row, name)
        # A missing value stays SQL NULL rather than JSON null.
        if name in JSON_COLUMNS and value is not None:
            value = Jsonb(value)
        result.append(value)
    return result


def _write(cursor, sql, rows, row_class):
    inserted = updated = 0
    if rows:
        columns = _columns(row_class)
        cursor.executemany(sql, [_values(row, columns) for row in rows], returning=True)
        for result in cursor.results():
            written = result.fetchone()
            if written is not None:
                inserted += written[0]
                updated += not written[0]
    return LoadCounts(inserted, updated)


def _load(conn, entities, states, sql, row_class):
    with conn.transaction(), conn.cursor() as cursor:
        _write(cursor, ENTITY_SQL, entities, Entity)
        return _write(cursor, sql, states, row_class)


def load_history(conn, batch):
    """Load one history file in one transaction."""
    return _load(conn, batch.entities, batch.states, HISTORY_SQL, HistoryState)


def load_live(conn, batch):
    """Load one live file in one transaction."""
    return _load(conn, batch.entities, batch.states, LIVE_SQL, LiveState)
