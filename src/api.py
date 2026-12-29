"""Backend for the web app: SeaWorld Orlando live waits, cached for 60 seconds.

Usage: python -m uvicorn src.api:app --port 8000
"""
import logging
import time
from datetime import datetime
from pathlib import Path

import requests
import yaml
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from src.extract import fetch_live
from src.live import LiveCache, LiveUnavailable, build_snapshot, load_excluded_ids
from src.raw_store import save_raw

ROOT = Path(__file__).resolve().parent.parent
PARK_ID = "27d64dee-d85e-48dc-ad6d-8077445cd946"  # SeaWorld Orlando

logger = logging.getLogger(__name__)


class Ride(BaseModel):
    id: str
    name: str
    status: str | None
    wait_min: int | None
    last_changed: datetime | None


class LiveResponse(BaseModel):
    park_id: str
    park_name: str
    checked_at: datetime
    checked_age_seconds: int
    rides: list[Ride]


def _park_name(park_id):
    parks = yaml.safe_load((ROOT / "config" / "parks.yaml").read_text())["parks"]
    return next(park["name"] for park in parks if park["id"] == park_id)


def _whole_seconds(value):
    """Older phone browsers cannot read more than three decimals in a time."""
    return value.replace(microsecond=0) if value is not None else None


def create_app(session, raw_dir, clock=time.monotonic):
    park_name = _park_name(PARK_ID)
    excluded = load_excluded_ids(ROOT / "config" / "not_rides.yaml", PARK_ID)

    def fetch():
        # One attempt: a visitor is waiting, and the cache tries again in a minute.
        result = fetch_live(PARK_ID, session, max_attempts=1)
        try:
            save_raw(raw_dir, result)
        except OSError:
            logger.exception("could not save the raw response")
        return build_snapshot(result.content, result.collected_at, excluded)

    cache = LiveCache(fetch, clock=clock)
    app = FastAPI(title="Orlando Parks Guide")

    @app.get("/api/parks/{park_id}/live")
    def live(park_id: str) -> LiveResponse:
        if park_id != PARK_ID:
            raise HTTPException(status_code=404, detail="Unknown park")
        try:
            snapshot, age = cache.get()
        except LiveUnavailable:
            raise HTTPException(status_code=503, detail="Live waits are unavailable") from None
        return LiveResponse(
            park_id=PARK_ID,
            park_name=park_name,
            checked_at=_whole_seconds(snapshot.checked_at),
            checked_age_seconds=int(age),
            rides=[
                Ride(
                    id=ride.ride_id,
                    name=ride.name,
                    status=ride.status,
                    wait_min=ride.wait_min,
                    last_changed=_whole_seconds(ride.last_changed),
                )
                for ride in snapshot.rides
            ],
        )

    return app


app = create_app(requests.Session(), ROOT / "data" / "raw")
