"""Load every raw history and live file into PostgreSQL.

Usage: docker compose run --rm --build app python -m src.load_main

Safe to re-run: rows that are already there unchanged are not written again.
"""
import logging
import os
import sys
from pathlib import Path

import psycopg

from src.load import apply_schema, load_history, load_live
from src.raw_store import (
    RawFileError,
    list_history_files,
    list_live_files,
    live_collected_at,
    read_raw,
)
from src.transform import TransformError, transform_history, transform_live

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CONNECT_TIMEOUT_SECONDS = 10
# Problems with one file. Anything else, such as a lost connection, stops the run.
FILE_ERRORS = (RawFileError, TransformError, psycopg.DataError, psycopg.IntegrityError)

logger = logging.getLogger(__name__)


def _load_each(paths, load_one):
    """Load file by file. Returns the totals and the number of files that failed."""
    files = inserted = updated = skipped = failed = 0
    for path in paths:
        try:
            counts, skipped_openings = load_one(path)
        except FILE_ERRORS as exc:
            logger.error("%s: %s", path, exc)
            failed += 1
            continue
        files += 1
        inserted += counts.inserted
        updated += counts.updated
        skipped += skipped_openings
    return (files, inserted, updated, skipped), failed


def run(conn, data_dir):
    """Load all files under data_dir. conn must be in autocommit mode. Returns the exit code."""
    history = list_history_files(data_dir / "raw_history")
    live = list_live_files(data_dir / "raw")
    if not history and not live:
        logger.warning("no files to load under %s", data_dir)
        return 1
    apply_schema(conn)

    def load_history_file(path):
        batch = transform_history(read_raw(path))
        return load_history(conn, batch), batch.skipped_openings

    def load_live_file(path):
        batch = transform_live(read_raw(path), live_collected_at(path))
        return load_live(conn, batch), 0

    totals, history_failed = _load_each(history, load_history_file)
    logger.info("history: files=%d inserted=%d updated=%d skipped_openings=%d", *totals)
    totals, live_failed = _load_each(live, load_live_file)
    logger.info("live: files=%d inserted=%d updated=%d", *totals[:3])

    failed = history_failed + live_failed
    logger.info("failed_files=%d", failed)
    return 1 if failed else 0


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    # Never log the URL or a connection error message: both can contain the password.
    url = os.environ.get("DATABASE_URL")
    if not url:
        logger.error("DATABASE_URL environment variable is missing.")
        return 1
    try:
        conn = psycopg.connect(url, autocommit=True, connect_timeout=CONNECT_TIMEOUT_SECONDS)
    except psycopg.Error as exc:
        logger.error("cannot connect to the database (%s). Is it running?", type(exc).__name__)
        return 1
    with conn:
        return run(conn, DATA_DIR)


if __name__ == "__main__":
    sys.exit(main())
