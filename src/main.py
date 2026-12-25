"""Module 1 smoke check: connect to PostgreSQL and report server info."""
import logging
import os
import sys

import psycopg

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def main():
    # Never log the URL itself: it contains the password.
    url = os.environ.get("DATABASE_URL")
    if not url:
        logger.error("DATABASE_URL environment variable is missing.")
        sys.exit(1)

    try:
        with psycopg.connect(url) as conn:
            version = conn.execute("SELECT version();").fetchone()[0]
            logger.info("PostgreSQL Version: %s", version)

            timezone = conn.execute("SHOW timezone;").fetchone()[0]
            logger.info("Database Timezone: %s", timezone)

    except psycopg.Error as e:
        logger.error("Database connection or query failed: %s", e)
        sys.exit(1)

    logger.info("Database check OK")


if __name__ == "__main__":
    main()