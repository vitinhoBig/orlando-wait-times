import os
from datetime import date, datetime, timedelta, timezone

from scripts.backfill_history import PARK_TZ, SETTLE_DAYS, is_settled

DAY = date(2026, 12, 1)


def downloaded_at(tmp_path, when):
    """A file whose modification time says it was downloaded at `when`."""
    path = tmp_path / "park.json.gz"
    path.write_bytes(b"x")
    os.utime(path, (when.timestamp(), when.timestamp()))
    return path


def park_noon(days_after):
    day = DAY + timedelta(days=days_after)
    return datetime(day.year, day.month, day.day, 12, tzinfo=PARK_TZ)


def test_missing_file_is_not_settled(tmp_path):
    assert not is_settled(tmp_path / "missing.json.gz", DAY)


def test_download_on_last_settle_day_is_not_settled(tmp_path):
    path = downloaded_at(tmp_path, park_noon(SETTLE_DAYS))
    assert not is_settled(path, DAY)


def test_download_after_settle_days_is_settled(tmp_path):
    path = downloaded_at(tmp_path, park_noon(SETTLE_DAYS + 1))
    assert is_settled(path, DAY)


def test_download_date_is_read_in_park_time(tmp_path):
    # 02:00 UTC on the first settled date is still the evening before in Orlando.
    day = DAY + timedelta(days=SETTLE_DAYS + 1)
    when = datetime(day.year, day.month, day.day, 2, tzinfo=timezone.utc)
    path = downloaded_at(tmp_path, when)
    assert not is_settled(path, DAY)
