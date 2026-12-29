"""Live waits for the web app: turn one /live response into the list of rides."""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml

from src.transform import transform_live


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
