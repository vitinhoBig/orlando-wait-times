# Orlando Wait Times

[![CI](https://github.com/vitinhoBig/orlando-wait-times/actions/workflows/ci.yml/badge.svg)](https://github.com/vitinhoBig/orlando-wait-times/actions/workflows/ci.yml)

Continuous collector and forecasting pipeline for theme park wait times in Orlando, FL.

> Status: under construction (Module 1).

## Data sources

Wait times: [Powered by ThemeParks.wiki](https://www.themeparks.wiki/)

## Load the data

The load reads every file under `data/raw_history/` and `data/raw/`. It is safe to re-run: rows
already in the database are not written again.

```bash
docker compose run --rm --build app python -m src.load_main
```

It exits with an error if a file could not be loaded; the log names the file, and the others are
still loaded.

### Weekly sync

The free history window is 30 days, so run both steps at least once a week. Download first
(needs `THEMEPARKS_API_KEY` in `.env` and the virtual environment):

```bash
source venv/bin/activate && set -a && source .env && set +a && python scripts/backfill_history.py
```

Then load:

```bash
docker compose run --rm --build app python -m src.load_main
```

## Tests

```bash
python -m pytest -v
```

Load tests need their own PostgreSQL database, whose name must end in `_test`: they drop its
tables. Without it they are skipped (in CI they fail). Create it once:

```bash
docker compose up -d db
```

```bash
docker compose exec db createdb -U orlando orlando_waits_test
```

Then run everything, listing any skipped test:

```bash
set -a; source .env; set +a
TEST_DATABASE_URL="postgresql://orlando:$POSTGRES_PASSWORD@127.0.0.1:5434/orlando_waits_test" python -m pytest -v -rs
```

## Run with Docker

Requires Docker Desktop.

```bash
cp .env.example .env
# set POSTGRES_PASSWORD in .env (e.g. openssl rand -hex 16)
docker compose up -d db
docker compose run --rm app
docker compose down
```

The app currently runs a database smoke check (Module 1). PostgreSQL is exposed
only on `127.0.0.1:5434`; all timestamps are stored in UTC.