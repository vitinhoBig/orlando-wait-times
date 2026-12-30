"""Live waits for the web app: turn one /live response into the list of rides."""
import logging
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import requests
import yaml

from src.extract import FetchError
from src.transform import TransformError, transform_live

logger = logging.getLogger(__name__)


class LiveUnavailable(Exception):
    """Raised when no fetch has succeeded yet."""


@dataclass(frozen=True)
class RideWait:
    ride_id: str
    name: str
    status: str | None
    wait_min: int | None
    last_changed: datetime | None  # when the value last changed, not when it was checked


@dataclass(frozen=True)
class Snapshot:
    checked_at: datetime  # UTC, when we got the response
    rides: tuple[RideWait, ...]


def load_excluded_ids(path, park_id):
    """Ids of the attractions of one park that are not rides."""
    parks = yaml.safe_load(Path(path).read_text())["parks"]
    return frozenset(entry["id"] for entry in parks.get(park_id, []))


def build_snapshot(content, collected_at, excluded_ids=frozenset()):
    """Rides only: open ones first, then by name. A wait is kept only while open."""
    batch = transform_live(content, collected_at)
    states = {state.entity_id: state for state in batch.states}
    rides = []
    for entity in batch.entities:
        if entity.entity_type != "ATTRACTION" or entity.entity_id in excluded_ids:
            continue
        state = states[entity.entity_id]
        rides.append(
            RideWait(
                ride_id=entity.entity_id,
                name=entity.name,
                status=state.status,
                wait_min=state.standby_wait_min if state.status == "OPERATING" else None,
                last_changed=state.last_updated,
            )
        )
    rides.sort(key=lambda ride: (ride.status != "OPERATING", ride.name.casefold()))
    return Snapshot(checked_at=collected_at, rides=tuple(rides))


class LiveCache:
    """Keeps the last good snapshot and tries upstream at most once per TTL."""

    def __init__(self, fetch, ttl_seconds=60, clock=time.monotonic, wall=time.time):
        self._fetch = fetch
        self._ttl = ttl_seconds
        self._clock = clock
        self._wall = wall
        self._lock = threading.Lock()
        self._snapshot = None
        self._fetched_at = None
        self._attempted_at = None

    def get(self):
        """(snapshot, seconds since it was fetched). A failed refresh keeps the old one."""
        with self._lock:
            if self._attempted_at is None or self._since(self._attempted_at) >= self._ttl:
                self._refresh()
            if self._snapshot is None:
                raise LiveUnavailable("no successful fetch yet")
            return self._snapshot, self._since(self._fetched_at)

    def _now(self):
        return self._clock(), self._wall()

    def _since(self, stamp):
        """Seconds since stamp. The monotonic clock stops while a Mac sleeps and the wall
        clock can be set back, so the larger of the two is used."""
        monotonic, wall = stamp
        return max(self._clock() - monotonic, self._wall() - wall)

    def _refresh(self):
        try:
            snapshot = self._fetch()
        except (FetchError, TransformError, requests.RequestException):
            logger.exception("could not refresh live waits")
        else:
            self._snapshot, self._fetched_at = snapshot, self._now()
        finally:
            self._attempted_at = self._now()
