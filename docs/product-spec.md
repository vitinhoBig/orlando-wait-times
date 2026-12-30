# Product spec: Orlando Parks Guide

## Problem

Visitors lose time deciding what to do next. Wait times, ride locations, ride rules and show
times live in different places, and none of them consider who is in the group.

## Users

- Tourists on a one-day visit, often a family with children of different heights.
- Locals who go for a few hours and want the best use of a short visit.

## MVP

One park, on a phone browser. The user can:

1. See every ride with its current wait, status and when that value was updated.
2. See rides and their own position on a map.
3. Open a ride and read its requirements, with a link to the official source.
4. Describe the group: number of people, each child's height, thrill level, things to avoid.
5. Get an ordered "what to do next" list, with the reason for each suggestion.

## After the MVP

- Shows in the plan, using published showtimes.
- More parks.
- Predicted waits instead of current waits (time-series model on the collected history).
- Portuguese and Spanish interface.

## Out of scope for now

Native iOS or Android apps, accounts, payments, ticket sales, background location tracking.

## Stack

| Layer | Choice | Why |
|---|---|---|
| Collector and data | Python, PostgreSQL (existing) | Already built and tested |
| Backend | FastAPI | Same language and test tools as the pipeline |
| Frontend | React, TypeScript, Vite, installable web app | One codebase, no app store, geolocation over HTTPS |
| Map | MapLibre with OpenStreetMap data | Open source; choose a tile provider when building the map |

## Data sources

| Data | Source | Notes |
|---|---|---|
| Waits, status, showtimes | `GET /v1/entity/{park}/live` | Updates about once a minute |
| Coordinates | `GET /v1/entity/{park}/children` | `location` can be null |
| Minimum height, may get wet | `GET /v1/entity/{id}` | `minimumHeight` in cm, `mayGetWet`; not on every ride |
| Park hours and events | `GET /v1/entity/{park}/schedule` | Next 30 days |
| Health, companion, loose items, footwear | Official park safety guide | Curated by hand, not in the API contract |

Spec: https://api.themeparks.wiki/docs/v1.yaml

History: `GET /v1/entity/{park}/history?date=YYYY-MM-DD` returns every change of one park-local
day. The free key reaches 30 days back, so `scripts/backfill_history.py` run once a week keeps a
gap-free history without a server. The always-on collector can therefore wait for phase 6.

## Ride requirements record

Stored in `data_curated/requirements/<park>.yaml`, one entry per ride, versioned in Git.
These are our own structured facts, not copied text from the guide.

```yaml
- entity_id: <ThemeParks.wiki UUID>
  name: <ride name>
  min_height_cm: <int | null | unknown>
  companion_below_cm: <int | null | unknown>
  expectant_mothers: <not_allowed | advised_against | no_restriction_stated | unknown>
  heart_condition: <not_allowed | advised_against | no_restriction_stated | unknown>
  back_neck_condition: <not_allowed | advised_against | no_restriction_stated | unknown>
  motion_sickness: <advised_against | no_restriction_stated | unknown>
  loose_items: <not_allowed | must_be_secured | no_restriction_stated | unknown>
  hats: <not_allowed | must_be_secured | no_restriction_stated | unknown>
  glasses: <not_allowed | must_be_secured | no_restriction_stated | unknown>
  backpacks: <not_allowed | must_be_secured | no_restriction_stated | unknown>
  footwear: <required | not_permitted | no_restriction_stated | unknown>
  source_url: <official page or PDF>
  source_version: <version printed on the document>
  verified_on: <YYYY-MM-DD>
```

Use the park's own strength of wording. "Not allowed" and "not recommended" are different values.

## Guide logic, version 1

Rules, not machine learning, so every suggestion can be explained.

1. **Filter.** Drop rides that are not `OPERATING`, or that a stated height rule excludes for the
   members riding. Health answers filter on the device only. Unknown values are flagged, not
   hidden.
2. **Score** each remaining ride: cost = walking minutes + wait minutes; benefit = preference
   match. Walking uses straight-line distance times a detour factor until real paths exist.
3. **Order** greedily from the user's position. Recompute when a ride changes status.
4. **Explain**: "12 min wait, 4 min walk, matches thrill: high".

If our last successful check is older than 15 minutes, say so and lower confidence.
`lastUpdated` is when a value last changed, not when it was checked.

## Definition of done for the MVP

- Works on a phone over HTTPS, tested by walking in the real park.
- Every ride in the chosen park has a requirements record with a source and a date.
- A test proves health answers and GPS position never leave the device.
- The guide's reasons match the data shown on screen.

## Phases

| # | Phase | Result |
|---|---|---|
| 1 | Data | Parse live and history responses into Postgres; weekly history sync |
| 1b | Live waits | SeaWorld Orlando only, run locally: a FastAPI endpoint with live waits cached for 60 seconds, and one React page listing each ride with wait, status, update time and the ThemeParks.wiki link. No map, group form or deploy |
| 2 | Catalogue | Measure how many rides have coordinates and height in the API, then curated requirements and validation tests |
| 3 | Backend | Endpoints for rides, live waits, requirements and shows |
| 4 | Web app | List, map with position, ride page, group form |
| 5 | Guide | Scoring rules, reasons, shows |
| 6 | Deploy | API, web app and 5-minute collector online, with a gap alert |
| 7 | Prediction | Baseline, then gradient boosting with walk-forward validation |
