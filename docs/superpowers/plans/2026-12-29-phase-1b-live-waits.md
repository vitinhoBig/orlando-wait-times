# Phase 1b: Live Waits Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A phone page listing each SeaWorld Orlando ride with wait, status and update time, served by our own backend, run locally.

**Architecture:** FastAPI fetches `/live` with the existing `fetch_live`, parses it with the existing `transform_live`, and keeps the result in memory for 60 seconds. A React page polls our endpoint; Vite proxies `/api` to the backend in development. No database in this phase.

**Tech Stack:** Python 3.13, FastAPI, uvicorn; React 19, TypeScript, Vite, Vitest.

**Spec:** `docs/product-spec.md`, phase 1b.

## What `lastUpdated` means (checked 2026-12-29)

It is when the value last **changed**, not when it was last checked.

- https://www.themeparks.wiki/api says "`lastUpdated` is when the value last changed". The OpenAPI file only says "Last update timestamp".
- SeaWorld, park closed: `lastUpdated` equals the last `/history` change to the second for all 17 rides that changed that day. Two polls 17 seconds apart moved no timestamp.
- 29 days of SeaWorld history: during 74% of operating time between changes, the last change was over 15 minutes old.
- Neither `/live` nor `/history` gives a "last checked" time we can use.

So the 15-minute warning uses the age of **our last successful fetch**. It cannot detect a frozen feed at ThemeParks.wiki or at the park.

## Approaches

| Approach | Trade-off |
|---|---|
| **Cache in the API process, fetch on request (chosen)** | Smallest; no database. Cache is lost on restart and each process has its own |
| Serve from `live_states` with a collector running | Matches phase 6, but needs a scheduler and database now |
| Browser calls ThemeParks.wiki | Ruled out by `CLAUDE.md` |

## Global Constraints

- The browser never calls ThemeParks.wiki.
- `waitTime: null` means no value, never zero. Keep `status` next to it.
- Every screen that shows wait times carries a "Powered by ThemeParks.wiki" link.
- Timestamps in UTC; convert to `America/New_York` only for display.
- Raw API responses are kept as gzip in `data/raw/` via `save_raw`.
- Never commit anything under `data/`. No park logos or wording that implies an official app.
- SeaWorld Orlando id: `27d64dee-d85e-48dc-ad6d-8077445cd946`. Cache TTL: 60 s. Stale limit: over 900 s.
- Tests: `source venv/bin/activate`, then `python -m pytest -v`.
- Out of scope: map, group form, deploy, installable manifest and icons, shows, single-rider and paid queues.

## Review Focus

1. ThemeParks.wiki fails after a good fetch: old list with its true age, warning after 15 minutes (tasks 2 and 4).
2. The phone cannot reach our backend: keep the list, say it could not refresh (task 4).
3. The tab is reopened after hours in a pocket: fetch at once, never present old waits as current (task 4).
4. A status we do not know: "Status unknown", no wait (tasks 1 and 4).
5. Many requests arrive as the cache expires: one upstream call (task 2).

## Slices

- **PR 1** `phase-1b-live-api`: tasks 1 to 3 (includes the spec row and this plan).
- **PR 2** `phase-1b-live-page`: task 4.

Each PR ends with "How it works" (3 to 5 bullets) and the decision most likely to be questioned, then `sleep 15; gh pr checks --watch` and `gh pr merge --squash --delete-branch`. Commits end with `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`.

---

### Task 1: Ride snapshot and the freshness rule

**Files:**
- Create: `src/live.py`, `tests/test_live.py`, `config/not_rides.yaml`
- Modify: `docs/product-spec.md` (guide logic), `docs/decisions.md`

**Interfaces:**
- Consumes: `transform_live(content: bytes, collected_at: datetime) -> LiveBatch` from `src/transform.py`.
- Produces: frozen dataclasses `RideWait(ride_id: str, name: str, status: str | None, wait_min: int | None, last_changed: datetime | None)` and `Snapshot(checked_at: datetime, rides: tuple[RideWait, ...])`; `build_snapshot(content: bytes, collected_at: datetime, excluded_ids: frozenset[str] = frozenset()) -> Snapshot`; `load_excluded_ids(path: Path, park_id: str) -> frozenset[str]`.

**Rides only:** `/entity/{park}/children` returns no `attractionType` (checked 2026-12-29), so `config/not_rides.yaml` lists, per park id, the attractions that are not rides, each with `id`, `name` and `why`. For SeaWorld: the five Howl-O-Scream 2026 haunted houses and three play areas. New non-rides must be added by hand. Extra tests: `test_excluded_ids_are_dropped`, `test_seaworld_list_excludes_non_rides_only` (8 unique ids, each with name and why; Mako's id not among them).

- [ ] **Step 1: Create the branch** `git switch -c phase-1b-live-api`

- [ ] **Step 2: Write the failing tests**

```python
import json
from datetime import datetime, timezone

from src.live import build_snapshot

PARK = "27d64dee-d85e-48dc-ad6d-8077445cd946"
NOW = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)


def record(ride_id, name="Ride", status="OPERATING", wait=25, kind="ATTRACTION"):
    return {"id": ride_id, "name": name, "entityType": kind, "status": status,
            "queue": {"STANDBY": {"waitTime": wait}}, "lastUpdated": "2026-12-29T14:00:00.000Z"}


def snapshot(*records):
    return build_snapshot(json.dumps({"id": PARK, "liveData": list(records)}).encode(), NOW)


def test_only_rides_are_listed():
    assert [r.ride_id for r in snapshot(record("a"), record("s", kind="SHOW")).rides] == ["a"]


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
```

- [ ] **Step 3: Run** `python -m pytest tests/test_live.py -v`. Expected: FAIL, no module `src.live`.
- [ ] **Step 4: Implement `build_snapshot` in `src/live.py`**: join `batch.states` to `batch.entities` by `entity_id`.
- [ ] **Step 5: Run the same command.** Expected: PASS.
- [ ] **Step 6: Fix the spec.** Replace "If the last update is older than 15 minutes, say so and lower confidence." with "If our last successful check is older than 15 minutes, say so and lower confidence. `lastUpdated` is when a value last changed, not when it was checked."
- [ ] **Step 7: Add decision "003: Freshness of live values (2026-12-29)"** to `docs/decisions.md` with the evidence and limit from the top of this plan.
- [ ] **Step 8: Commit** `src/live.py tests/test_live.py docs/product-spec.md docs/decisions.md docs/superpowers/plans/2026-12-29-phase-1b-live-waits.md`, message "Build a ride snapshot from a live response".

### Task 2: 60-second cache

**Files:**
- Modify: `src/live.py`, `tests/test_live.py`

**Interfaces:**
- Produces: `LiveCache(fetch: Callable[[], Snapshot], ttl_seconds: int = 60, clock: Callable[[], float] = time.monotonic)`; `LiveCache.get() -> tuple[Snapshot, float]` (snapshot, seconds since its successful fetch); `LiveUnavailable(Exception)`.

- [ ] **Step 1: Write the failing tests**

```python
import threading
import time

import pytest

from src.extract import FetchError
from src.live import LiveCache, LiveUnavailable


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class Fetch:
    def __init__(self):
        self.calls, self.fail = 0, False

    def __call__(self):
        self.calls += 1
        if self.fail:
            raise FetchError("down")
        return f"snapshot {self.calls}"


def test_cached_for_60_seconds():
    clock, fetch = Clock(), Fetch()
    cache = LiveCache(fetch, clock=clock)
    assert cache.get() == ("snapshot 1", 0)
    clock.now = 59
    assert cache.get() == ("snapshot 1", 59)
    clock.now = 60
    assert cache.get() == ("snapshot 2", 0)


def test_failed_refresh_serves_last_good_with_its_true_age_and_waits_to_retry():
    clock, fetch = Clock(), Fetch()
    cache = LiveCache(fetch, clock=clock)
    cache.get()
    fetch.fail, clock.now = True, 1000
    assert cache.get() == ("snapshot 1", 1000)
    clock.now = 1059
    cache.get()
    assert fetch.calls == 2


def test_nothing_fetched_yet_raises_and_waits_to_retry():
    fetch = Fetch()
    fetch.fail = True
    cache = LiveCache(fetch, clock=Clock())
    for _ in range(2):
        with pytest.raises(LiveUnavailable):
            cache.get()
    assert fetch.calls == 1


def test_concurrent_requests_make_one_upstream_call():
    fetch = Fetch()

    def slow():
        time.sleep(0.05)
        return fetch()

    cache = LiveCache(slow)
    threads = [threading.Thread(target=cache.get) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert fetch.calls == 1
```

- [ ] **Step 2: Run** `python -m pytest tests/test_live.py -v`. Expected: FAIL, cannot import `LiveCache`.
- [ ] **Step 3: Implement** with one `threading.Lock` held around the refresh. The TTL counts from the last attempt, successful or not. Catch `FetchError`, `TransformError` and `requests.RequestException`, and log them.
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** both files, message "Cache the live snapshot for 60 seconds".

### Task 3: Endpoint

**Files:**
- Create: `src/api.py`, `tests/test_api.py`
- Modify: `src/extract.py`, `tests/test_extract.py`, `requirements.txt`, `requirements-dev.txt`, `README.md`

**Interfaces:**
- Consumes: `LiveCache`, `build_snapshot`, `LiveUnavailable`; `save_raw(base_dir, result)`.
- Produces: `fetch_live(park_id, session, sleep=time.sleep, max_attempts=MAX_ATTEMPTS)`; `create_app(session: requests.Session, raw_dir: Path, clock=time.monotonic) -> FastAPI`; module-level `app`.
- `GET /api/parks/{park_id}/live`, SeaWorld only:

```json
{"park_id": "27d64dee-…", "park_name": "SeaWorld Orlando",
 "checked_at": "2026-12-29T15:00:00Z", "checked_age_seconds": 12,
 "rides": [{"id": "…", "name": "Mako", "status": "OPERATING",
            "wait_min": 25, "last_changed": "2026-12-29T14:00:00Z"}]}
```

Other park id: 404. Nothing fetched yet: 503 `{"detail": "Live waits are unavailable"}`.

- [ ] **Step 1: Pin dependencies.** `requirements.txt`: `fastapi==0.170.1`, `uvicorn==0.58.0`, `starlette==1.11.2`, `pydantic==2.14.4`, `pydantic_core==2.50.5`, `annotated-doc==0.0.7`, `annotated-types==0.9.0`, `anyio==4.16.0`, `click==8.5.1`, `h11==0.16.0`, `opentelemetry-api==1.46.2`, `typing_extensions==4.16.0`, `typing-inspection==0.4.5`. `requirements-dev.txt`: `httpx2==2.18.4`, `httpcore2==2.18.4`, `truststore==0.10.5`. Run `pip install -r requirements-dev.txt`.
- [ ] **Step 2: Write the failing tests.** In `tests/test_extract.py`:

```python
def test_max_attempts_one_does_not_retry_or_sleep():
    session, sleep = FakeSession([FakeResponse(500)]), SleepRecorder()
    with pytest.raises(FetchError):
        fetch_live(PARK, session, sleep, max_attempts=1)
    assert session.calls == 1 and sleep.waits == []
```

`tests/test_api.py`, using `TestClient`, `tmp_path` and the `FakeSession`/`FakeResponse` pattern:

```python
test_returns_rides              # 200, body has exactly the keys above, park_name "SeaWorld Orlando"
test_missing_wait_is_json_null  # response.json()["rides"][0]["wait_min"] is None
test_two_requests_one_upstream_call   # session.calls == 1
test_other_park_is_404          # and session.calls == 0
test_upstream_down_is_503       # FakeResponse(500); session.calls == 1
test_bad_payload_is_503         # content=b"not json"
test_saves_raw_response         # len(list(tmp_path.rglob("*.json.gz"))) == 1
test_raw_save_failure_still_returns_200   # raw_dir is an existing file
```

- [ ] **Step 3: Run** `python -m pytest tests/test_api.py tests/test_extract.py -v`. Expected: FAIL.
- [ ] **Step 4: Implement.** Plain `def` route (runs in the threadpool). The fetch passed to `LiveCache` calls `fetch_live(..., max_attempts=1)`, then `save_raw` (log and ignore `OSError`), then `build_snapshot`. Park name comes from `config/parks.yaml`, excluded ids from `config/not_rides.yaml`. `app = create_app(requests.Session(), <repo>/data/raw)`. No CORS headers.
- [ ] **Step 5: Run** `python -m pytest -v`. Expected: PASS.
- [ ] **Step 6: Check the real thing:** `python -m uvicorn src.api:app --port 8000`, then `curl -s http://127.0.0.1:8000/api/parks/27d64dee-d85e-48dc-ad6d-8077445cd946/live`. Expected: SeaWorld rides.
- [ ] **Step 7: Add the run command to `README.md`, commit** these files, message "Serve SeaWorld live waits", open PR 1.

### Task 4: Ride list page

**Files:**
- Create: `web/package.json`, `web/package-lock.json`, `web/tsconfig.json`, `web/vite.config.ts`, `web/index.html`, `web/src/main.tsx`, `web/src/App.tsx`, `web/src/api.ts`, `web/src/format.ts`, `web/src/styles.css`, `web/src/App.test.tsx`
- Modify: `.gitignore`, `.dockerignore`, `.github/workflows/ci.yml`, `README.md`

**Interfaces:**
- Consumes: the JSON of task 3.
- Produces: `fetchLive(): Promise<LiveResponse>` in `api.ts`; `waitLabel(ride: Ride): string`, `statusLabel(status: string | null): string`, `parkTime(iso: string): string` in `format.ts`.

**What the page shows:**

```
SeaWorld Orlando
Checked 10:00 AM ET

Mako                        25 min
Open · changed 9:00 AM ET

Penguin Trek        No wait posted
Open · changed 9:40 AM ET

Kraken
Closed · changed Dec 28, 10:02 AM ET

Powered by ThemeParks.wiki
```

| Case | Text |
|---|---|
| `OPERATING`, `DOWN`, `CLOSED`, `REFURBISHMENT` | Open, Temporarily down, Closed, Refurbishment |
| any other status | Status unknown |
| open, `wait_min` null | No wait posted |
| not open | no wait shown |
| loading | Loading waits… |
| first fetch failed | Live waits are unavailable. |
| later fetch failed | Couldn't refresh. Showing the last waits we got. |
| checked age over 900 s | These waits were checked over 15 minutes ago and may be wrong. |
| no rides | No rides reported right now. |

The link goes to `https://www.themeparks.wiki/` and is on every state.

- [ ] **Step 1: Create the branch** `git switch -c phase-1b-live-page` from updated `main`.
- [ ] **Step 2: Set up `web/`** with pinned versions: `react`/`react-dom` 19.3.1, `vite` 8.4.6, `@vitejs/plugin-react` 6.4.0, `typescript` 7.1.2, `vitest` 5.1.2, `jsdom` 31.3.0, `@testing-library/react` 16.3.3, `@testing-library/dom` 10.4.2, `@types/react` 19.3.4, `@types/react-dom` 19.3.0. Scripts: `dev`, `test` (`vitest run`), `build` (`tsc --noEmit && vite build`). Proxy `/api` to `http://127.0.0.1:8000`. Ignore `web/node_modules/` and `web/dist/` in `.gitignore`, and `web/` in `.dockerignore`.
- [ ] **Step 3: Write the failing tests** in `App.test.tsx`, with `fetch` stubbed and fake timers:

```
lists each ride with wait, status and changed time in New York time
a missing wait shows "No wait posted" and no "0 min" anywhere
a real zero shows "0 min"
a closed ride shows "Closed" and no wait
an unknown status shows "Status unknown"
attribution link is present while loading, on error and with data
checked_age_seconds 901 warns; 900 does not
a ride changed hours ago with a recent check does not warn
a failed refresh keeps the list and says it couldn't refresh
after 15 minutes of failed refreshes the warning appears
becoming visible again fetches at once
```

- [ ] **Step 4: Run** `npm --prefix web test`. Expected: FAIL.
- [ ] **Step 5: Implement.** Fetch on load, every 60 s, and on `visibilitychange` to visible. Age shown = `checked_age_seconds` + time since the response arrived, re-evaluated at least every 30 s, so the device clock's absolute value does not matter. Single column, readable at 375 px.
- [ ] **Step 6: Run** `npm --prefix web test` and `npm --prefix web run build`. Expected: PASS.
- [ ] **Step 7: Add to the `test` job in `ci.yml`** (the only check branch protection requires): `actions/setup-node@v6` with Node 26, then `npm ci`, `npm test`, `npm run build` in `web`.
- [ ] **Step 8: Run both servers and check the page** at 375 px width: ride list, link, and stopping the backend shows the "couldn't refresh" text.
- [ ] **Step 9: Document in `README.md` how to open the page on a phone** over home Wi-Fi: `npm --prefix web run dev -- --host`, the Mac's address from `ipconfig getifaddr en0`, port 5173. The backend stays on `127.0.0.1`; Vite forwards `/api`.
- [ ] **Step 10: Commit** the files by name, message "Add the live waits page", open PR 2.

## Before phase 6 (deploy)

ThemeParks.wiki's terms forbid re-serving the feed as data. The endpoint exists for our page only; before it goes online it needs a decision on how to keep others from using it as a feed.
