"""Load tests against a real PostgreSQL test database. All rows are invented."""
from dataclasses import replace
from datetime import datetime, timezone

import psycopg
import pytest

from src.load import LoadCounts, load_history, load_live
from src.transform import Entity, HistoryBatch, HistoryState, LiveBatch, LiveState
from tests.db_support import connect_test_database

PARK = "00000000-0000-0000-0000-00000000000a"
RIDE = "00000000-0000-0000-0000-000000000001"


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


MIDNIGHT = utc(2026, 12, 20, 5)
NOON = utc(2026, 12, 20, 17)

RIDE_ENTITY = Entity(RIDE, PARK, "Test Coaster", "ATTRACTION", seen_at=MIDNIGHT)
EVENT = HistoryState(
    entity_id=RIDE,
    valid_from=NOON,
    record_type="event",
    observed_at=NOON,
    status="OPERATING",
    standby_wait_min=25,
    single_rider_wait_min=None,
    paid_standby_wait_min=None,
    queue={"STANDBY": {"waitTime": 25}},
    showtimes=None,
    changed=["status"],
)
LATER = replace(EVENT, valid_from=utc(2026, 12, 20, 18), observed_at=utc(2026, 12, 20, 18))
LIVE = LiveState(
    entity_id=RIDE,
    collected_at=NOON,
    last_updated=NOON,
    status="OPERATING",
    standby_wait_min=30,
    single_rider_wait_min=None,
    paid_standby_wait_min=None,
    queue={"STANDBY": {"waitTime": 30}},
    showtimes=None,
    operating_hours=[{"type": "Operating", "startTime": "2026-12-20T14:00:00Z"}],
)


def history(*states, entity=RIDE_ENTITY):
    return HistoryBatch([entity], list(states), skipped_openings=0)


def live(*states):
    return LiveBatch([replace(RIDE_ENTITY, seen_at=NOON)], list(states))


def rows(conn, query):
    return conn.execute(query).fetchall()


def test_second_load_changes_nothing(db):
    assert load_history(db, history(EVENT, LATER)) == LoadCounts(2, 0)
    assert load_live(db, live(LIVE)) == LoadCounts(1, 0)

    assert load_history(db, history(EVENT, LATER)) == LoadCounts(0, 0)
    assert load_live(db, live(LIVE)) == LoadCounts(0, 0)
    assert rows(db, "SELECT count(*) FROM history_states") == [(2,)]
    assert rows(db, "SELECT count(*) FROM live_states") == [(1,)]


def test_redownloaded_day_inserts_new_and_updates_changed(db):
    load_history(db, history(EVENT))
    corrected = replace(EVENT, standby_wait_min=40, queue={"STANDBY": {"waitTime": 40}})

    assert load_history(db, history(corrected, LATER)) == LoadCounts(1, 1)

    assert rows(db, "SELECT standby_wait_min FROM history_states ORDER BY valid_from") == [
        (40,),
        (25,),
    ]


def test_load_is_committed(db):
    load_history(db, history(EVENT))

    with connect_test_database() as other:
        assert rows(other, "SELECT count(*) FROM history_states") == [(1,)]


def test_older_file_keeps_newer_name(db):
    renamed = replace(RIDE_ENTITY, name="New Name", seen_at=utc(2026, 12, 21, 5))
    load_history(db, history(entity=renamed))

    load_history(db, history(entity=RIDE_ENTITY))

    assert rows(db, "SELECT name FROM entities") == [("New Name",)]


def test_newer_file_updates_name(db):
    load_history(db, history(entity=RIDE_ENTITY))

    load_history(db, history(entity=replace(RIDE_ENTITY, name="New Name", seen_at=NOON)))

    assert rows(db, "SELECT name FROM entities") == [("New Name",)]


def test_opening_never_replaces_a_stored_event(db):
    load_history(db, history(EVENT))
    opening = replace(EVENT, record_type="opening", status="CLOSED", changed=None)

    assert load_history(db, history(opening)) == LoadCounts(0, 0)

    assert rows(db, "SELECT record_type, status FROM history_states") == [
        ("event", "OPERATING")
    ]


def test_event_replaces_a_stored_opening(db):
    load_history(db, history(replace(EVENT, record_type="opening", changed=None)))

    assert load_history(db, history(EVENT)) == LoadCounts(0, 1)

    assert rows(db, "SELECT record_type FROM history_states") == [("event",)]


def test_bad_record_rolls_back_whole_file(db):
    too_big = replace(LATER, standby_wait_min=2**40)

    with pytest.raises(psycopg.DataError):
        load_history(db, history(EVENT, too_big))

    assert rows(db, "SELECT count(*) FROM entities") == [(0,)]
    assert rows(db, "SELECT count(*) FROM history_states") == [(0,)]


def test_history_and_live_both_survive(db):
    load_history(db, history(EVENT))
    load_live(db, live(LIVE))

    assert rows(db, "SELECT standby_wait_min FROM history_states") == [(25,)]
    assert rows(db, "SELECT standby_wait_min FROM live_states") == [(30,)]


def test_nulls_and_utc_round_trip(db):
    no_queue = replace(EVENT, observed_at=None, standby_wait_min=None, queue=None)
    null_wait = replace(LATER, standby_wait_min=None, queue={"STANDBY": {"waitTime": None}})

    load_history(db, history(no_queue, null_wait))

    first, second = rows(
        db,
        "SELECT valid_from, observed_at, standby_wait_min, queue IS NULL, queue,"
        " showtimes IS NULL, changed FROM history_states ORDER BY valid_from",
    )
    assert first == (NOON, None, None, True, None, True, ["status"])
    assert second[2:5] == (None, False, {"STANDBY": {"waitTime": None}})


def test_empty_batch_loads_nothing(db):
    assert load_history(db, HistoryBatch([], [], 0)) == LoadCounts(0, 0)
    assert load_live(db, LiveBatch([], [])) == LoadCounts(0, 0)
