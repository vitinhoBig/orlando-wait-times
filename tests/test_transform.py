"""Transform tests. Every response here is invented; nothing is copied from data/."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from src.transform import TransformError, transform_history, transform_live

PARK = "00000000-0000-0000-0000-00000000000a"
RIDE = "00000000-0000-0000-0000-000000000001"
NOON = "2026-12-20T17:00:00Z"


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def event(time=NOON, **fields):
    record = {
        "time": time,
        "changed": ["status"],
        "status": "OPERATING",
        "queue": {"STANDBY": {"waitTime": 25}},
    }
    record.update(fields)
    return record


def entity(history=(), opening=None, **fields):
    record = {"id": RIDE, "name": "Test Coaster", "entityType": "ATTRACTION"}
    record["history"] = list(history)
    if opening is not None:
        record["opening"] = opening
    record.update(fields)
    return record


def history_response(*entities, day="2026-12-20"):
    body = {"id": PARK, "range": {"from": day, "to": day}, "entities": list(entities)}
    return json.dumps(body).encode()


def states(*events, opening=None):
    return transform_history(history_response(entity(events, opening))).states


def test_event_maps_to_columns():
    batch = transform_history(history_response(entity([event()])))

    [state] = batch.states
    assert state.entity_id == RIDE
    assert state.valid_from == utc(2026, 12, 20, 17)
    assert state.observed_at == utc(2026, 12, 20, 17)
    assert state.record_type == "event"
    assert state.status == "OPERATING"
    assert state.standby_wait_min == 25
    assert state.queue == {"STANDBY": {"waitTime": 25}}
    assert state.showtimes is None
    assert state.changed == ["status"]
    [ride] = batch.entities
    assert (ride.entity_id, ride.park_id) == (RIDE, PARK)
    assert (ride.name, ride.entity_type) == ("Test Coaster", "ATTRACTION")
    assert batch.skipped_openings == 0


def test_null_wait_stays_none_and_zero_stays_zero():
    [empty, zero] = states(
        event(queue={"STANDBY": {"waitTime": None}}),
        event(time="2026-12-20T18:00:00Z", queue={"STANDBY": {"waitTime": 0}}),
    )

    assert empty.standby_wait_min is None
    assert zero.standby_wait_min == 0


def test_missing_queue_missing_standby_and_null_standby_differ():
    no_queue = event(time="2026-12-20T15:00:00Z")
    del no_queue["queue"]
    no_standby = event(
        time="2026-12-20T16:00:00Z", queue={"RETURN_TIME": {"state": "FINISHED"}}
    )
    null_standby = event(queue={"STANDBY": {"waitTime": None}})

    first, second, third = states(no_queue, no_standby, null_standby)

    assert [s.standby_wait_min for s in (first, second, third)] == [None, None, None]
    assert first.queue is None
    assert second.queue == {"RETURN_TIME": {"state": "FINISHED"}}
    assert third.queue == {"STANDBY": {"waitTime": None}}


def test_single_rider_and_paid_standby_waits():
    [state] = states(
        event(
            queue={
                "STANDBY": {"waitTime": 40},
                "SINGLE_RIDER": {"waitTime": 15},
                "PAID_STANDBY": {"waitTime": 10},
            }
        )
    )

    assert state.single_rider_wait_min == 15
    assert state.paid_standby_wait_min == 10


def test_times_inside_queue_and_showtimes_become_utc():
    [state] = states(
        event(
            queue={
                "RETURN_TIME": {
                    "state": "AVAILABLE",
                    "returnStart": "2026-12-20T09:10:00-05:00",
                    "returnEnd": None,
                }
            },
            showtimes=[
                {
                    "type": "Performance",
                    "startTime": "2026-12-20T20:00:00-05:00",
                    "endTime": "2026-12-20T20:30:00-05:00",
                }
            ],
        )
    )

    assert state.queue["RETURN_TIME"] == {
        "state": "AVAILABLE",
        "returnStart": "2026-12-20T14:10:00Z",
        "returnEnd": None,
    }
    assert state.showtimes == [
        {
            "type": "Performance",
            "startTime": "2026-12-21T01:00:00Z",
            "endTime": "2026-12-21T01:30:00Z",
        }
    ]


@pytest.mark.parametrize("bad", ["2026-12-20T17:00:00", "noon", None])
def test_time_without_zone_is_rejected(bad):
    with pytest.raises(TransformError):
        states(event(time=bad))


def test_unknown_queue_type_is_kept():
    queue = {"BOARDING_GROUP": {"currentGroupStart": 12}}

    [state] = states(event(queue=queue))

    assert state.queue == queue


def test_opening_is_marked_and_keeps_observed_at():
    opening = {
        "time": "2026-12-20T05:00:00Z",
        "observedAt": "2026-12-20T02:00:00Z",
        "status": "CLOSED",
    }

    [state] = states(opening=opening)

    assert state.record_type == "opening"
    assert state.valid_from == utc(2026, 12, 20, 5)
    assert state.observed_at == utc(2026, 12, 20, 2)
    assert state.changed is None


@pytest.mark.parametrize(
    "fields",
    [{}, {"status": None}, {"status": None, "showtimes": []}, {"queue": {}}],
)
def test_empty_openings_are_skipped_and_counted(fields):
    opening = {"time": "2026-12-20T05:00:00Z", **fields}

    batch = transform_history(history_response(entity(opening=opening)))

    assert batch.states == []
    assert batch.skipped_openings == 1
    assert len(batch.entities) == 1


def test_opening_with_only_a_null_standby_queue_is_kept():
    opening = {
        "time": "2026-12-20T05:00:00Z",
        "status": None,
        "queue": {"STANDBY": {"waitTime": None}},
    }

    [state] = states(opening=opening)

    assert state.observed_at is None
    assert state.queue == {"STANDBY": {"waitTime": None}}


def test_event_replaces_opening_at_the_same_instant():
    opening = {"time": NOON, "observedAt": NOON, "status": "CLOSED"}

    [state] = states(event(), opening=opening)

    assert state.record_type == "event"
    assert state.status == "OPERATING"


def test_identical_duplicates_collapse():
    assert len(states(event(), event())) == 1


def test_conflicting_duplicates_are_rejected():
    with pytest.raises(TransformError, match=RIDE):
        states(event(), event(status="DOWN"))


@pytest.mark.parametrize(
    "day, midnight",
    [("2026-12-20", utc(2026, 12, 20, 5)), ("2026-06-20", utc(2026, 6, 20, 4))],
)
def test_entity_seen_at_is_park_midnight_in_utc(day, midnight):
    batch = transform_history(history_response(entity(), day=day))

    assert batch.entities[0].seen_at == midnight


@pytest.mark.parametrize(
    "content",
    [
        b"<html>Bad gateway</html>",
        b'{"error": "not found"}',
        b"[]",
        history_response({"id": RIDE, "entityType": "ATTRACTION", "history": []}),
        history_response(entity(["not a record"])),
    ],
)
def test_bad_content_raises_transform_error(content):
    with pytest.raises(TransformError):
        transform_history(content)


@pytest.mark.parametrize("wait", ["15", 1.5, True])
def test_non_integer_wait_is_rejected(wait):
    with pytest.raises(TransformError):
        states(event(queue={"STANDBY": {"waitTime": wait}}))


COLLECTED = utc(2026, 12, 20, 17, 5)


def live_entry(**fields):
    record = {
        "id": RIDE,
        "name": "Test Coaster",
        "entityType": "ATTRACTION",
        "status": "OPERATING",
        "queue": {"STANDBY": {"waitTime": 30}},
        "lastUpdated": "2026-12-20T17:00:50.861Z",
    }
    record.update(fields)
    return record


def live_response(*entries):
    return json.dumps({"id": PARK, "liveData": list(entries)}).encode()


def test_live_entry_maps_to_columns():
    hours = [
        {
            "type": "Operating",
            "startTime": "2026-12-20T09:00:00-05:00",
            "endTime": "2026-12-20T22:00:00-05:00",
        }
    ]
    content = live_response(live_entry(operatingHours=hours, forecast=[{"waitTime": 5}]))

    batch = transform_live(content, COLLECTED)

    [state] = batch.states
    assert state.entity_id == RIDE
    assert state.collected_at == COLLECTED
    assert state.last_updated == utc(2026, 12, 20, 17, 0, 50, 861000)
    assert state.status == "OPERATING"
    assert state.standby_wait_min == 30
    assert state.operating_hours == [
        {
            "type": "Operating",
            "startTime": "2026-12-20T14:00:00Z",
            "endTime": "2026-12-21T03:00:00Z",
        }
    ]
    [ride] = batch.entities
    assert (ride.park_id, ride.seen_at) == (PARK, COLLECTED)


def test_live_entry_without_queue_has_no_waits():
    entry = live_entry()
    del entry["queue"]

    [state] = transform_live(live_response(entry), COLLECTED).states

    assert state.queue is None
    assert state.standby_wait_min is None
    assert state.status == "OPERATING"


@pytest.mark.parametrize(
    "collected_at",
    [
        datetime(2026, 12, 20, 17, 5),
        datetime(2026, 12, 20, 12, 5, tzinfo=timezone(timedelta(hours=-5))),
    ],
)
def test_live_requires_utc_collected_at(collected_at):
    with pytest.raises(ValueError):
        transform_live(live_response(live_entry()), collected_at)


def test_live_identical_duplicates_collapse():
    content = live_response(live_entry(), live_entry())

    assert len(transform_live(content, COLLECTED).states) == 1


def test_live_conflicting_duplicate_is_rejected():
    content = live_response(live_entry(), live_entry(status="DOWN"))

    with pytest.raises(TransformError, match=RIDE):
        transform_live(content, COLLECTED)


@pytest.mark.parametrize(
    "content",
    [b"not json", b'{"id": "x"}', live_response({"id": RIDE})],
)
def test_live_bad_content_raises_transform_error(content):
    with pytest.raises(TransformError):
        transform_live(content, COLLECTED)
