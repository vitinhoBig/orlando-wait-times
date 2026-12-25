"""Extract: fetch live data for one park from the ThemeParks.wiki API."""
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://api.themeparks.wiki/v1"
USER_AGENT = "orlando-wait-times/0.2 (+https://github.com/vitinhoBig/orlando-wait-times)"
TIMEOUT_SECONDS = 10
MAX_ATTEMPTS = 3
MAX_RETRY_AFTER_SECONDS = 60


@dataclass(frozen=True)
class FetchResult:
    park_id: str
    collected_at: datetime  # UTC, when the response arrived
    status_code: int
    content: bytes
    attempts: int


class FetchError(Exception):
    """Raised when a park could not be fetched."""


def _retry_after_seconds(response):
    """Seconds from the Retry-After header, capped; None if missing or invalid."""
    value = response.headers.get("Retry-After")
    try:
        return min(int(value), MAX_RETRY_AFTER_SECONDS)
    except (TypeError, ValueError):
        return None


def fetch_live(park_id, session, sleep=time.sleep):
    url = f"{BASE_URL}/entity/{park_id}/live"

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = session.get(
                url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS
            )
        except (requests.ConnectionError, requests.Timeout) as exc:
            logger.warning("park %s attempt %d: network error: %s", park_id, attempt, exc)
            wait = 2 ** attempt
        else:
            if response.status_code == 200:
                return FetchResult(
                    park_id=park_id,
                    collected_at=datetime.now(timezone.utc),
                    status_code=200,
                    content=response.content,
                    attempts=attempt,
                )
            #   Handle a non-200 response, following the table above:
            #   - 429: wait = _retry_after_seconds(response) or 2 ** attempt
            #   - 500-599: wait = 2 ** attempt
            #   - anything else: raise FetchError (include park_id and status code)
            #   Then log a warning with park_id, attempt, status code and wait.
            if response.status_code == 429:
                wait = _retry_after_seconds(response) or 2 ** attempt
            elif 500 <= response.status_code <= 599:
                wait = 2 ** attempt
            else:
                raise FetchError(f"park {park_id}: unexpected status code {response.status_code}")

            
            logger.warning(
                "park %s attempt %d: HTTP %d, retrying in %ds",
                park_id, attempt, response.status_code, wait,
            )

        if attempt < MAX_ATTEMPTS:
            sleep(wait)

    raise FetchError(f"park {park_id}: failed after {MAX_ATTEMPTS} attempts")