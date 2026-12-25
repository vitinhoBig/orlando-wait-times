"""Backfill past wait times from the ThemeParks.wiki history API into the raw zone.

One request returns one park for one park-local day (every recorded change).
Oldest days go first, because the free 30-day window moves forward every day.

Usage (from the repo root, venv active):
    set -a; source .env; set +a        # .env holds THEMEPARKS_API_KEY
    python scripts/backfill_history.py

Safe to re-run: days downloaded after the archive settled are skipped, the others
are fetched again. Running it once a week keeps the history without gaps.
"""
import gzip
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yaml

BASE_URL = os.environ.get("THEMEPARKS_BASE_URL", "https://api.themeparks.wiki/v1")
USER_AGENT = "orlando-wait-times/0.2 (+https://github.com/vitinhoBig/orlando-wait-times)"
ROOT = Path(os.environ.get("PROJECT_ROOT", Path(__file__).resolve().parent.parent))
CONFIG = ROOT / "config" / "parks.yaml"
OUT_DIR = ROOT / "data" / "raw_history"
PARK_TZ = ZoneInfo("America/New_York")
TIMEOUT_SECONDS = 60
MAX_ATTEMPTS = 4
MAX_WAIT_SECONDS = 120
SETTLE_DAYS = 4  # the archive trails live data by 2 to 3 days

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


class BudgetExhausted(Exception):
    """The hourly history budget is spent; run the script again later."""


def get(session, url, params=None):
    """GET with retries. Returns the response for 200 and 403, raises otherwise."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        wait = 2 ** attempt
        try:
            response = session.get(url, params=params, timeout=TIMEOUT_SECONDS)
        except (requests.ConnectionError, requests.Timeout) as exc:
            logger.warning("attempt %d: network error: %s", attempt, type(exc).__name__)
        else:
            if response.status_code in (200, 403):
                return response
            if response.status_code == 429:
                try:
                    wait = int(response.headers.get("Retry-After", wait))
                except ValueError:
                    pass
                if wait > MAX_WAIT_SECONDS:
                    raise BudgetExhausted(f"server asked to wait {wait}s")
            elif response.status_code < 500:
                response.raise_for_status()
            logger.warning("attempt %d: HTTP %d", attempt, response.status_code)
        if attempt < MAX_ATTEMPTS:
            time.sleep(wait)
    raise RuntimeError(f"failed after {MAX_ATTEMPTS} attempts: {url}")


def save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(gzip.compress(content))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def is_settled(path, day):
    """True if the file exists and was downloaded after the archive settled for that day."""
    if not path.exists():
        return False
    downloaded = datetime.fromtimestamp(path.stat().st_mtime, PARK_TZ).date()
    return downloaded > day + timedelta(days=SETTLE_DAYS)


def main():
    api_key = os.environ.get("THEMEPARKS_API_KEY")
    if not api_key:
        logger.error("THEMEPARKS_API_KEY is missing.")
        sys.exit(1)

    with open(CONFIG) as f:
        parks = yaml.safe_load(f)["parks"]

    saved = skipped = refused = failed = 0
    with requests.Session() as session:
        session.headers.update({"User-Agent": USER_AGENT, "X-API-Key": api_key})

        try:
            me = get(session, f"{BASE_URL}/me").json()
        except requests.HTTPError as exc:
            logger.error("could not read the plan (HTTP %d). Check the key.", exc.response.status_code)
            sys.exit(1)
        today = datetime.now(PARK_TZ).date()
        # Ask for one day more than advertised: near midnight UTC the limit can be off by one.
        first = date.fromisoformat(me["historyEarliestDate"]) - timedelta(days=1)
        logger.info("plan=%s, earliest day=%s", me["tier"], me["historyEarliestDate"])

        day = first
        while day < today:  # today is still incomplete
            for park in parks:
                path = OUT_DIR / day.isoformat() / f"{park['id']}.json.gz"
                if is_settled(path, day):
                    skipped += 1
                    continue
                try:
                    response = get(
                        session,
                        f"{BASE_URL}/entity/{park['id']}/history",
                        params={"date": day.isoformat()},
                    )
                except BudgetExhausted as exc:
                    logger.error("history budget spent (%s). Run again later.", exc)
                    sys.exit(75)
                except (RuntimeError, requests.HTTPError) as exc:
                    logger.error("%s %s: %s", day, park["name"], exc)
                    failed += 1
                    continue
                if response.status_code == 403:
                    refused += 1
                    continue
                save(path, response.content)
                saved += 1
                logger.info("%s %-26s %7.1f KB", day, park["name"], len(response.content) / 1024)
            day += timedelta(days=1)

    logger.info(
        "done: saved=%d skipped=%d outside_window=%d failed=%d", saved, skipped, refused, failed
    )
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
