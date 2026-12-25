import os
from datetime import date, datetime, timedelta, timezone

import pytest

from scripts import backfill_history
from scripts.backfill_history import PARK_TZ, SETTLE_DAYS, BudgetExhausted, get, is_settled

DAY = date(2026, 12, 1)
URL = "https://example.invalid/history"


class FakeResponse:
    def __init__(self, status_code, headers=None):
        self.status_code = status_code
        self.headers = headers or {}


class FakeSession:
    """Returns queued responses in order."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        return self.responses.pop(0)


@pytest.fixture
def waits(monkeypatch):
    """Replace time.sleep and record the requested waits."""
    recorded = []
    monkeypatch.setattr(backfill_history.time, "sleep", recorded.append)
    return recorded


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


def test_short_429_is_retried(waits):
    session = FakeSession([FakeResponse(429, {"Retry-After": "5"}), FakeResponse(200)])
    assert get(session, URL).status_code == 200
    assert session.calls == 2
    assert waits == [5]


def test_long_retry_after_exhausts_budget(waits):
    session = FakeSession([FakeResponse(429, {"Retry-After": "3600"})])
    with pytest.raises(BudgetExhausted):
        get(session, URL)
    assert session.calls == 1
    assert waits == []


def test_403_is_returned_without_retry(waits):
    session = FakeSession([FakeResponse(403)])
    assert get(session, URL).status_code == 403
    assert session.calls == 1
    assert waits == []
