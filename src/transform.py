"""Transform: turn one raw API response into rows. No database access."""
import json
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PARK_TZ = ZoneInfo("America/New_York")
TIME_KEYS = {"returnStart", "returnEnd", "startTime", "endTime"}


class TransformError(Exception):
    """Raised when a response does not look like what we expect."""


@dataclass(frozen=True)
class Entity:
    entity_id: str
    park_id: str
    name: str
    entity_type: str
    seen_at: datetime


@dataclass(frozen=True)
class HistoryState:
    """The full state of one entity from valid_from on."""

    entity_id: str
    valid_from: datetime
    record_type: str  # "event" or "opening"
    observed_at: datetime | None
    status: str | None
    standby_wait_min: int | None
    single_rider_wait_min: int | None
    paid_standby_wait_min: int | None
    queue: dict | None
    showtimes: list | None
    changed: list | None


@dataclass(frozen=True)
class HistoryBatch:
    entities: list
    states: list
    skipped_openings: int


@dataclass(frozen=True)
class LiveState:
    """What one poll reported for one entity."""

    entity_id: str
    collected_at: datetime
    last_updated: datetime | None
    status: str | None
    standby_wait_min: int | None
    single_rider_wait_min: int | None
    paid_standby_wait_min: int | None
    queue: dict | None
    showtimes: list | None
    operating_hours: list | None


@dataclass(frozen=True)
class LiveBatch:
    entities: list
    states: list


def parse_utc(value):
    """Parse an ISO 8601 time that carries its zone, and convert it to UTC."""
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise TransformError(f"not a time: {value!r}") from exc
    if parsed.tzinfo is None:
        raise TransformError(f"time without a zone: {value!r}")
    return parsed.astimezone(timezone.utc)


@contextmanager
def _reading():
    """Report any surprise in the shape of a response as TransformError."""
    try:
        yield
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise TransformError(f"unexpected response: {type(exc).__name__}: {exc}") from exc


def _text(record, key):
    value = record[key]
    if not isinstance(value, str):
        raise TransformError(f"{key} is not text: {value!r}")
    return value


def _utc_times(value):
    """Copy of value with the times inside it rewritten in UTC."""
    if isinstance(value, list):
        return [_utc_times(item) for item in value]
    if not isinstance(value, dict):
        return value
    return {
        key: parse_utc(item).strftime("%Y-%m-%dT%H:%M:%SZ")
        if key in TIME_KEYS and item is not None
        else _utc_times(item)
        for key, item in value.items()
    }


def _wait(queue, kind):
    value = ((queue or {}).get(kind) or {}).get("waitTime")
    if value is not None and type(value) is not int:
        raise TransformError(f"{kind} waitTime is not a whole number: {value!r}")
    return value


def _state_fields(record):
    """The columns that history and live records have in common."""
    queue = record.get("queue")
    return {
        "status": record.get("status"),
        "standby_wait_min": _wait(queue, "STANDBY"),
        "single_rider_wait_min": _wait(queue, "SINGLE_RIDER"),
        "paid_standby_wait_min": _wait(queue, "PAID_STANDBY"),
        "queue": _utc_times(queue),
        "showtimes": _utc_times(record.get("showtimes")),
    }


def _entity(record, park_id, seen_at):
    return Entity(
        entity_id=_text(record, "id"),
        park_id=park_id,
        name=_text(record, "name"),
        entity_type=_text(record, "entityType"),
        seen_at=seen_at,
    )


def _is_empty_opening(opening):
    return (
        opening.get("status") is None
        and not opening.get("queue")
        and not opening.get("showtimes")
    )


def _history_state(entity_id, record, record_type):
    valid_from = parse_utc(record["time"])
    observed_at = valid_from
    if record_type == "opening":
        seen = record.get("observedAt")
        observed_at = parse_utc(seen) if seen is not None else None
    return HistoryState(
        entity_id=entity_id,
        valid_from=valid_from,
        record_type=record_type,
        observed_at=observed_at,
        changed=record.get("changed"),
        **_state_fields(record),
    )


def _add_history_state(states, state):
    """Keep one state per entity and instant; an event beats an opening."""
    key = (state.entity_id, state.valid_from)
    kept = states.get(key)
    if kept is None or (kept.record_type, state.record_type) == ("opening", "event"):
        states[key] = state
    elif (kept.record_type, state.record_type) != ("event", "opening") and kept != state:
        raise TransformError(
            f"two different records for {state.entity_id} at {state.valid_from.isoformat()}"
        )


def transform_history(content):
    """Rows from one /history response: one park, one park-local day."""
    entities = {}
    states = {}
    skipped = 0
    with _reading():
        body = json.loads(content)
        park_id = _text(body, "id")
        day = date.fromisoformat(body["range"]["from"])
        seen_at = datetime(day.year, day.month, day.day, tzinfo=PARK_TZ).astimezone(timezone.utc)
        for record in body["entities"]:
            entity = _entity(record, park_id, seen_at)
            entities[entity.entity_id] = entity
            opening = record.get("opening")
            if opening is not None:
                if _is_empty_opening(opening):
                    skipped += 1
                else:
                    _add_history_state(
                        states, _history_state(entity.entity_id, opening, "opening")
                    )
            for event in record.get("history") or []:
                _add_history_state(states, _history_state(entity.entity_id, event, "event"))
    return HistoryBatch(list(entities.values()), list(states.values()), skipped)


def transform_live(content, collected_at):
    """Rows from one /live response. forecast is not loaded; the raw file keeps it."""
    if collected_at.utcoffset() != timedelta(0):
        raise ValueError(f"collected_at must be UTC, got {collected_at!r}")
    entities = {}
    states = {}
    with _reading():
        body = json.loads(content)
        park_id = _text(body, "id")
        for record in body["liveData"]:
            entity = _entity(record, park_id, collected_at)
            updated = record.get("lastUpdated")
            state = LiveState(
                entity_id=entity.entity_id,
                collected_at=collected_at,
                last_updated=parse_utc(updated) if updated is not None else None,
                operating_hours=_utc_times(record.get("operatingHours")),
                **_state_fields(record),
            )
            if states.setdefault(entity.entity_id, state) != state:
                raise TransformError(f"two different records for {entity.entity_id}")
            entities[entity.entity_id] = entity
    return LiveBatch(list(entities.values()), list(states.values()))
