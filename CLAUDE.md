# Orlando Parks Guide

Mobile-first web app that guides visitors and locals through Orlando theme parks: live wait
times, ride locations, the user's position, ride requirements, shows, and a personal plan for
the group. Built on the wait-time collector already in this repo.

Read `docs/product-spec.md` before planning any feature.

## Language

Talk to Victor in English. Code, commits, PRs and docs are in English too.

## Commands

- Tests: `python -m pytest -v` (never bare `pytest`)
- Database: `docker compose up -d db` (Postgres 18 on `127.0.0.1:5434`)
- App container: `docker compose run --rm app`
- History sync (weekly): `set -a; source .env; set +a; python scripts/backfill_history.py`
- Check compose without printing secrets: `docker compose config -q`

The machine is a Mac: use BSD-compatible flags (`sed -i ''`, `cat -e`).

## Workflow

1. One small slice per branch and PR. `main` is protected: PR plus green `test` check.
2. Plan first for anything touching more than two files. Wait for approval.
3. Write tests with the code. Run them and show the output before saying it is done.
4. Stage files by name, never `git add .`.
5. After pushing: `sleep 15; gh pr checks --watch`, then `gh pr merge --squash --delete-branch`.
6. End each PR with a short "How it works" for Victor: 3 to 5 bullets he could repeat in an
   interview, plus the one decision most likely to be questioned.

## Model

Default: Sonnet 5.6 on high effort. Suggest Opus 5.6 only when it is really necessary:

- the same bug or failing test survives two real attempts;
- a design choice that is expensive to reverse and has no clear best option (for example a data
  model that later phases depend on, or deploy security);
- a change that cuts across most of the codebase.

In those cases, say so in one line with the reason before going on, and wait. Victor switches
the model himself. When the hard part is done, tell him to switch back to Sonnet. Otherwise do
not bring up models.

## Architecture rules

- Python 3.13. Extract, transform and load stay separate modules in `src/`.
- Store all timestamps in UTC (`datetime.now(timezone.utc)`, `timestamptz`). Convert to
  `America/New_York` only for display and features.
- Raw API responses are kept as gzip in `data/raw/`, written to a temp file and then renamed.
- `waitTime: null` means no value, never zero. Keep `status` next to it.
- Loads are idempotent (upsert on a natural key).
- The browser never calls ThemeParks.wiki. It calls our backend, which caches.

## Data rules

- Never commit anything under `data/`, and never offer bulk download or a public data feed.
- Every screen that shows wait times carries a "Powered by ThemeParks.wiki" link.
- Never commit or print `.env` or API keys.
- Public sources only. Nothing internal from any employer.
- No park logos, characters or wording that implies an official app.

## Safety and privacy rules

- Ride requirements come from the park's official guide. Each record stores `source_url` and
  `verified_on`. If a value is unknown, store `unknown` and show "Check with the park".
- Never invent, infer or copy a requirement from a similar ride.
- Never tell a user a ride is safe for them. Show what the park states and link to it.
- Pregnancy, heart conditions, other health answers and GPS position stay on the device. Do not
  send them to the backend, log them or put them in URLs.
