# Phase 2: Catalogue (SeaWorld Orlando)

Status: **approved 2026-12-30** with three changes (stricter value on disagreement, `official_app` and
`posted_sign` sources, app values added). No value below is verified yet.

## Intent

Give the app each ride's location and requirements, with a source a visitor can open. Where no
official page states a rule, the app says "Check with the park".

## API measurement (2026-12-30)

"Listed rides" are the 17 `ATTRACTION` entries of SeaWorld's `/live` minus `config/not_rides.yaml`.

| Field | Endpoint | Rides with a value |
|---|---|---|
| `location` | `/v1/entity/{park}/children` | 17 of 17 |
| `location` | `/v1/entity/{id}` | 17 of 17 |
| `minimumHeight` | `/v1/entity/{id}` | 0 of 17 |
| `mayGetWet` | `/v1/entity/{id}` | 0 of 17 |

- The API spec names `minimumHeight` and `mayGetWet` as optional keys. Control check: Magic
  Kingdom's TRON and Space Mountain do not return them either.
- So locations come from `/children` (one call), and every height is curated by hand.
- `/entity/{id}` returns `attractionType`, but it says `RIDE` for playgrounds, water play areas and
  a haunted house. `config/not_rides.yaml` is still needed.
- `SEAQuest: Legends of the Deep` is in `/children` but not in `/live` or the guide. Its page says
  it opens in 2027. It gets no record now.

## Sources

| Key | Page | Version |
|---|---|---|
| guide | <https://seaworld.com/orlando/-/media/commercial/seaworld-orlando/files/pdfs/swo_accessibility_guide_july_2026_english.pdf> | July 2026 (from the file name), 32 pages |
| policies | <https://seaworld.com/orlando/park-info/park-policies/> | none found |
| ride pages | `https://seaworld.com/orlando/...` (path in the table below) | none found |
| official_app | SeaWorld guest app, per ride | date seen left empty until verified |
| posted_sign | Sign at the ride entrance, per ride | date seen; none recorded yet |

PDF page numbers below match the printed "Page N of 32".

## Approaches for park-wide rules

| Option | How | Trade-off |
|---|---|---|
| **A (recommended)** | A `park_rules` block in the park's file, each rule with its own source and `verified_on`. Ride fields stay `unknown` unless a page states a rule for that ride. The reader combines both and labels the result "park-wide" | Keeps every claim traceable to the page that makes it. Needs a few lines of combine logic |
| B | Copy the park-wide value into all 17 rides | Simple to read, but each ride record would claim something no page says about that ride, and one change means 17 edits |
| C | Same as A, in a second file | No gain for one park; two files to keep in step |

## Proposed file

`data_curated/requirements/seaworld_orlando.yaml`. The record's shape is in
`docs/product-spec.md`.

Rules:

- `null` for a height means "the source states no such limit". `unknown` means "we do not know".
- A ride value beats a park rule. A park rule shows only when the ride value is `unknown` or
  `no_restriction_stated`, and is labelled park-wide.
- A record with `verified_on: null` is treated as `unknown` everywhere.
- Heights are stored in **inches**, as printed. Code converts to cm when needed. The spec says cm;
  converting by hand would add rounding and make checking harder.

## Changes to the spec's record

| Change | Why |
|---|---|
| `motion_sickness` gains `not_allowed` | The guide says riders with it "shall not ride" on many rides. The current values cannot say that |
| Add `high_blood_pressure` | Stated for 16 of 17 rides |
| Add `max_height_in` | Infinity Falls, Penguin Trek and Pipeline have a maximum |
| Add `handheld_infants` | Matters for every ride a small child may join with a companion |
| Add `other_listed` | Recent surgery, strobe effects, fear of heights and others |
| `min_height_cm` becomes `min_height_in`, `companion_below_in` | Units as printed |

## Park-wide rules to store

| Rule | Value | Source | What the source says (summary) |
|---|---|---|---|
| loose_items | must_be_secured | policies, "Guest Behavior and Conduct" | Leave in a locker or designated place, with a non-rider, or secured in a pocket |
| footwear | required | policies, "Appropriate Attire & Personal Items" | Shirts and shoes at all times |
| health (pregnancy, blood pressure, heart, neck, back, motion sickness, recent surgery) | not_allowed | guide p. 11 | "Do not ride if you know or suspect" any of these |
| hats | unknown | none found | |
| glasses | unknown | none found | |
| backpacks | unknown | none found | |
| companion definition | 14 or older, meets the ride's requirements | guide p. 13 | |
| height | applies to everyone, wheelchair users included | guide p. 11 | |
| oxygen tanks | not on any attraction | guide p. 13 | |

The guide (p. 13) mentions loose article requirements for specific rides but does not publish them.
So the app should say "posted signs may be stricter". The FAQ lists small lockers at six rides; a
locker is not a rule, so nothing is derived from it.

## Where official sources disagree

The stricter value is stored, every value is listed in `conflicts`, and the app shows "Official
sources disagree, check with the park". No source wins by default.

| Ride | Field | Values | Stored |
|---|---|---|---|
| Elmo's Choo Choo Train | minimum | guide and ride page: none; app: 36 | 36 |
| Elmo's Choo Choo Train | companion below | guide and ride page text: 36; ride page "Accessibility": 42 | 42 |
| Cookie Drop | companion below | guide and ride page text: 48; ride page "Accessibility": 42 | 48 |
| Infinity Falls | maximum | guide and ride page: 77; app: 78 | 77 |
| Penguin Trek | companion below | guide: 51; upgrade text on other ride pages: 48 | 51 |
| Sky Tower | companion below | guide and app: 48; ride page: "No Limit" | 48 |

Pipeline's maximum (78) is stated by its ride page and the app. The guide says nothing about a
maximum, which is silence rather than disagreement.

**Judgment call:** the rides list prints a bare "48 in Min. Height" label for Sky Tower, and the
Abby's, Slimey's, Cookie Drop and Elmo pages print similar labels beside "or with a companion".
These are recorded as notes and not counted. Counting them would give a hard minimum of 42 (Abby's,
Slimey's) or 48 (Cookie Drop, Sky Tower).

## Values to check: heights

"Or with a companion" means the source sets no hard minimum: `min_height_in` is `null` and the
number goes in `companion_below_in`. Check the ride page too.

| Ride | Guide page | Ride page | min | companion below | max | hand-held infants | Checked |
|---|---|---|---|---|---|---|---|
| Abby's Flower Tower | 16 | /sesame-street/attractions/abbys-flower-tower | null | 42 | null | not_allowed | [ ] |
| Cookie Drop | 16–17 | /sesame-street/attractions/cookie-drop | null | 48 ⚠ | null | not_allowed | [ ] |
| Elmo's Choo Choo Train | 17 | /sesame-street/attractions/elmos-choo-choo-train | 36 ⚠ | 42 ⚠ | null | not_allowed | [ ] |
| Expedition Odyssey Fire & Ice | 18 | /rides/expedition-odyssey-fire-ice | 39 | 48 | null | no_restriction_stated | [ ] |
| Flamingo Paddle Boats | 23 | /rides/paddle-boats | null | 56 | null | not_allowed | [ ] |
| Ice Breaker | 18–19 | /roller-coasters/ice-breaker | 48 | 54 | null | no_restriction_stated | [ ] |
| Infinity Falls | 19–20 | /rides/infinity-falls | 42 | 48 | 77 ⚠ | no_restriction_stated | [ ] |
| Journey to Atlantis | 20–21 | /rides/journey-to-atlantis | 42 | 48 | null | no_restriction_stated | [ ] |
| Kraken | 21 | /roller-coasters/kraken | 54 | null | null | no_restriction_stated | [ ] |
| Mako | 22 | /roller-coasters/mako | 54 | null | null | no_restriction_stated | [ ] |
| Manta | 22–23 | /roller-coasters/manta | 54 | null | null | no_restriction_stated | [ ] |
| Penguin Trek | 24–25 | /roller-coasters/penguin-trek | 42 | 51 ⚠ | 78 | no_restriction_stated | [ ] |
| Pipeline: The Surf Coaster | 25 | /roller-coasters/pipeline | 54 | null | 78 (ride page and app) | no_restriction_stated | [ ] |
| Sky Tower | 25–26 | /rides/sky-tower | null | 48 ⚠ | null | no_restriction_stated | [ ] |
| Slimey's Slider | 26 | /sesame-street/attractions/slimeys-slider | null | 42 | null | not_allowed | [ ] |
| Sunny Day Carousel | 26–27 | /sesame-street/attractions/sunny-day-carousel | null | 42 | null | bench_only | [ ] |
| Super Grover's Box Car Derby | 27–28 | /sesame-street/attractions/super-grovers-box-car-derby | 38 | 41 (printed "38 to 41") | null | no_restriction_stated | [ ] |

Ride page paths start with `https://seaworld.com/orlando`.

Flamingo Paddle Boats: the guide says "supervising companion" (14 or older); the ride page says
"adult". The guide's wording is stored.

## Values to check: health

Source for every cell: the guide page in the table above. `NA` = `not_allowed` (the guide says
"shall not ride" or "do not ride"). `—` = `no_restriction_stated` for that ride; the park-wide rule
from p. 11 still applies and must be shown.

| Ride | pregnancy | blood pressure | heart | neck or back | motion sickness | other listed | Checked |
|---|---|---|---|---|---|---|---|
| Abby's Flower Tower | NA | NA | NA | NA | — | recent surgery | [ ] |
| Cookie Drop | NA | NA | NA | NA | — | recent surgery | [ ] |
| Elmo's Choo Choo Train | NA | NA | NA | NA | — | recent surgery | [ ] |
| Expedition Odyssey Fire & Ice | NA | NA | NA | NA | NA | fear of heights; drugs or alcohol | [ ] |
| Flamingo Paddle Boats | NA | NA | NA | NA | NA | recent surgery | [ ] |
| Ice Breaker | NA | NA | NA | NA | NA | recent surgery; strobe; unusual sensation | [ ] |
| Infinity Falls | NA | NA | NA | NA | NA | recent surgery; severely impaired vision | [ ] |
| Journey to Atlantis | NA | NA | NA | NA | NA | recent surgery; strobe; dark enclosed places | [ ] |
| Kraken | NA | NA | NA | NA | NA | recent surgery; strobe; fear of heights | [ ] |
| Mako | NA | NA | NA | NA | NA | recent surgery; strobe; fear of heights | [ ] |
| Manta | NA | NA | NA | NA | NA | recent surgery; strobe; fear of heights | [ ] |
| Penguin Trek | NA | NA | NA | NA | NA | strobe; fear of heights | [ ] |
| Pipeline: The Surf Coaster | NA | NA | NA | NA | NA | recent surgery; strobe; fear of heights | [ ] |
| Sky Tower | — | — | — | — | — | fear of heights or enclosed spaces ("should not ride") | [ ] |
| Slimey's Slider | NA | NA | NA | NA | — | recent surgery | [ ] |
| Sunny Day Carousel | NA | NA | NA | NA | — | recent surgery | [ ] |
| Super Grover's Box Car Derby | NA | NA | NA | NA | NA | recent surgery; strobe; fear of heights | [ ] |

The guide also lists physical requirements (casts, limbs, prosthetics) and larger-rider limits
(pp. 11–12 and each ride). They are not stored in this phase; the ride screen links to the guide.

## Values to check: other fields

- `loose_items`, `hats`, `glasses`, `backpacks`, `footwear`: `unknown` for all 17 rides. Neither
  the guide nor the ride pages read state a rule for a specific ride.
- `may_get_wet`: Infinity Falls and Journey to Atlantis `true` (ride pages: "Soaked"), Flamingo
  Paddle Boats `true` ("Some Splashes"). The other 14 are `unknown`.

## Slices

1. **Catalogue file and validation** (one PR): the data file with every `verified_on` and app
   `seen_on` empty, `src/requirements.py`, tests, spec and decision 004.
2. **Verification** (one PR): Victor checks each ride and fills `verified_on` and `seen_on`.

## Not in this phase

Endpoints (phase 3), ride pages and the group form (phase 4), locations in the database, other
parks, physical requirements, refreshing the guide automatically.
