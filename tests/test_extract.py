import pytest
import requests

from src.extract import FetchError, fetch_live

PARK = "75ea578a-adc8-4116-a54d-dccb60765ef9"

class FakeResponse:
    def __init__(self, status_code, content=b'{"liveData": []}', headers=None):
        self.status_code = status_code
        self.content = content
        self.headers = headers or {}


class FakeSession:
    """Returns queued responses (or raises queued exceptions) in order."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def get(self, url, headers=None, timeout=None):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class SleepRecorder:
    def __init__(self):
        self.waits = []

    def __call__(self, seconds):
        self.waits.append(seconds)


def test_success_on_first_try():
    session, sleep = FakeSession([FakeResponse(200)]), SleepRecorder()
    result = fetch_live(PARK, session, sleep)
    assert result.attempts == 1
    assert result.collected_at.utcoffset().total_seconds() == 0
    assert sleep.waits == []


def test_retries_on_500_then_succeeds():
    session, sleep = FakeSession([FakeResponse(500), FakeResponse(200)]), SleepRecorder()
    result = fetch_live(PARK, session, sleep)
    assert result.attempts == 2
    assert sleep.waits == [2]


def test_429_respects_retry_after():
    outcomes = [FakeResponse(429, headers={"Retry-After": "7"}), FakeResponse(200)]
    session, sleep = FakeSession(outcomes), SleepRecorder()
    fetch_live(PARK, session, sleep)
    assert sleep.waits == [7]


def test_404_is_not_retried():
    session, sleep = FakeSession([FakeResponse(404)]), SleepRecorder()
    with pytest.raises(FetchError):
        fetch_live(PARK, session, sleep)
    assert session.calls == 1


def test_network_error_is_retried():
    outcomes = [requests.ConnectionError("boom"), FakeResponse(200)]
    session, sleep = FakeSession(outcomes), SleepRecorder()
    assert fetch_live(PARK, session, sleep).attempts == 2


def test_gives_up_after_max_attempts():
    session, sleep = FakeSession([FakeResponse(500)] * 3), SleepRecorder()
    with pytest.raises(FetchError):
        fetch_live(PARK, session, sleep)
    assert session.calls == 3
    assert sleep.waits == [2, 4]

def test_max_attempts_one_does_not_retry_or_sleep():
    session, sleep = FakeSession([FakeResponse(500)]), SleepRecorder()
    with pytest.raises(FetchError):
        fetch_live(PARK, session, sleep, max_attempts=1)
    assert session.calls == 1 and sleep.waits == []
