# Design decisions

## 001 — Raw payload storage (2026-10-26)

Measured with `scripts/spike_payload.py` (8 parks, one poll, measured at night):

| Metric | Per poll | Per day (288 polls) |
|---|---|---|
| Raw JSON | 229.2 KB | 64.5 MB |
| Gzip JSON | 29.4 KB | 8.3 MB |
| Attraction rows | 179 | 51,552 |

**Decision:** store raw responses as gzip files on disk (~3 GB/year), outside the
database and outside Git. Load only parsed rows into PostgreSQL (~19M rows/year).

**Why:** gzip shrinks the payload ~8x; raw data is kept to allow reprocessing
without calling the API again. Data is never committed, per ThemeParks.wiki terms.

**To revisit:** sizes were measured with parks closed; the collector logs response
size per poll, so this can be re-checked against a full day.

## 002 — Database tables for states (2026-12-29)

**Decision:** two state tables, `history_states` and `live_states`, plus `entities`.
`history_states` holds one row per recorded change, plus one per non-empty opening (the state
carried into a park day). This is about 3M rows/year for 8 parks (235,701 rows in 29 days) and
replaces the 19M rows/year estimate in 001. `live_states` holds one row per entity per loaded
poll and is not in that estimate: loading every 5-minute poll would again be about 19M, to decide
in phase 6. Raw files stay the source of truth; the tables can be rebuilt from them.

**Why:** it is not known whether history `time` and live `lastUpdated` use the same clock, so the
two sources are not merged. Each history record is a complete snapshot, so nothing is
forward-filled.

**Unexplained:** 463 openings have a queue that differs from the last recorded event before them.
430 of them differ from the previous day's own last event; for the other 33 the previous day had
no event, and the comparison is with an older one. Measured on 2026-12-25 over 8,571 openings that
had an earlier event to compare with. The cause is not known.

**To revisit:** a record that the archive later removes stays in the database until the tables are
rebuilt.

## 003 — Freshness of live values (2026-12-29)

**Decision:** warn that waits may be old only when our last successful fetch is over 15 minutes old.
`lastUpdated` is shown as "changed", and never used for the warning.

**Why:** `lastUpdated` is when the value last changed. The ThemeParks.wiki API page says so, and for
all 17 SeaWorld rides that changed on 2026-12-28 it matched the last `/history` change to the second
(one day, one park). In 29 days of SeaWorld history, during 74% of the operating time between two
changes, the last change was over 15 minutes old. No usable "last checked" time was found in
`/live` or `/history`.

**Limit:** this cannot detect a feed that froze at ThemeParks.wiki or at the park.

## 004 — Ride requirements catalogue (2026-12-30)

**Measured:** of SeaWorld's 17 listed rides, 17 have `location` and 0 have `minimumHeight` or
`mayGetWet` in the API. TRON and Space Mountain at Magic Kingdom returned neither. `attractionType`
says `RIDE` for playgrounds and water play areas too, so `config/not_rides.yaml` stays.

**Decision:** curate requirements in `data_curated/requirements/<park>.yaml`. Park-wide rules are
stored once with their own source, never copied into rides. When official sources disagree, the
stricter height is stored and all values are listed. Unverified records read as unknown.

**Why:** a rule copied into each ride would claim something no page says about that ride. Official
pages disagree with each other, and the July 2026 guide is not always the stricter one.

**Bare labels:** some ride pages and the SeaWorld app show a height with no rule beside it, such
as "Height Requirement 36 in", for rides that the guide lets a shorter child join with a companion.
These labels are kept as notes on their source and not counted. So Elmo's Choo Choo Train has no
hard minimum, only a companion height.

**Open for phase 5:** ranges such as "between 38 and 41 inches" do not say how to treat a child of
exactly 41 inches or in between whole inches. The printed number is stored.
