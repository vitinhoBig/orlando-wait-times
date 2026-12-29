import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

from src.live import build_snapshot, load_excluded_ids

PARK = "27d64dee-d85e-48dc-ad6d-8077445cd946"
NOW = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
NOT_RIDES = Path(__file__).resolve().parents[1] / "config" / "not_rides.yaml"
MAKO = "ac87a612-ca6b-4478-84e3-c3ac12bf34ca"


def record(ride_id, name="Ride", status="OPERATING", wait=25, kind="ATTRACTION"):
    return {"id": ride_id, "name": name, "entityType": kind, "status": status,
            "queue": {"STANDBY": {"waitTime": wait}}, "lastUpdated": "2026-12-29T14:00:00.000Z"}


def snapshot(*records, **kwargs):
    content = json.dumps({"id": PARK, "liveData": list(records)}).encode()
    return build_snapshot(content, NOW, **kwargs)


def test_only_rides_are_listed():
    assert [r.ride_id for r in snapshot(record("a"), record("s", kind="SHOW")).rides] == ["a"]


def test_excluded_ids_are_dropped():
    result = snapshot(record("a"), record("house"), excluded_ids=frozenset({"house"}))
    assert [r.ride_id for r in result.rides] == ["a"]


def test_missing_wait_is_none_never_zero():
    no_queue = record("b")
    del no_queue["queue"]
    assert [r.wait_min for r in snapshot(record("a", wait=None), no_queue).rides] == [None, None]


def test_real_zero_is_kept():
    assert snapshot(record("a", wait=0)).rides[0].wait_min == 0


def test_wait_is_dropped_unless_operating():
    rides = snapshot(record("a", status="DOWN"), record("b", status="SOMETHING_NEW")).rides
    assert [r.wait_min for r in rides] == [None, None]


def test_open_rides_come_first_then_by_name():
    rides = snapshot(record("1", "Alpha", "CLOSED"), record("2", "Zulu"), record("3", "Bravo")).rides
    assert [r.name for r in rides] == ["Bravo", "Zulu", "Alpha"]


def test_times():
    result = snapshot(record("a"))
    assert result.checked_at == NOW
    assert result.rides[0].last_changed == datetime(2026, 12, 29, 14, 0, tzinfo=timezone.utc)


def test_seaworld_list_excludes_non_rides_only():
    entries = yaml.safe_load(NOT_RIDES.read_text())["parks"][PARK]
    ids = load_excluded_ids(NOT_RIDES, PARK)
    assert len(entries) == len(ids) == 8
    assert all(entry["name"] and entry["why"] for entry in entries)
    assert MAKO not in ids


def test_park_without_a_list_excludes_nothing():
    assert load_excluded_ids(NOT_RIDES, "another-park") == frozenset()
