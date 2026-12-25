import gzip 
from datetime import datetime, timedelta, timezone

import pytest

from src.extract import FetchResult
from src.raw_store import (
    RawFileError,
    list_history_files,
    list_live_files,
    live_collected_at,
    raw_path,
    read_raw,
    save_raw,
)

PARK = "75ea578a-adc8-4116-a54d-dccb60765ef9"
WHEN = datetime(2026, 10, 31, 20, 5, 1, tzinfo=timezone.utc)


def test_raw_path_layout(tmp_path):
    path = raw_path(tmp_path, PARK, WHEN)
    assert path == tmp_path / "2026" / "10" / "31" / PARK / "20261031T200501Z.json.gz"


def test_raw_path_rejects_non_utc(tmp_path):
    orlando = timezone(timedelta(hours=-4))
    with pytest.raises(ValueError):
        raw_path(tmp_path, PARK, WHEN.astimezone(orlando))


def test_save_raw_roundtrip(tmp_path):
    content = b'{"hello": "world"}'
    result = FetchResult(
        park_id=PARK,
        collected_at=WHEN,
        status_code=200,
        content=content,
        attempts=1,
    )

    path = save_raw(tmp_path, result)

    assert path.exists()
    assert gzip.decompress(path.read_bytes()) == content
    assert not any(tmp_path.rglob("*.tmp"))


def touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    return path


def test_read_raw_returns_saved_bytes(tmp_path):
    path = save_raw(tmp_path, FetchResult(PARK, WHEN, 200, b'{"a": 1}', 1))

    assert read_raw(path) == b'{"a": 1}'


def test_read_raw_rejects_corrupt_file(tmp_path):
    path = tmp_path / "bad.json.gz"
    path.write_bytes(b"this is not gzip")

    with pytest.raises(RawFileError, match="bad.json.gz"):
        read_raw(path)


def test_read_raw_rejects_truncated_file(tmp_path):
    path = tmp_path / "cut.json.gz"
    path.write_bytes(gzip.compress(b'{"a": 1}' * 100)[:20])

    with pytest.raises(RawFileError, match="cut.json.gz"):
        read_raw(path)


def test_history_files_are_sorted_and_skip_tmp(tmp_path):
    second = touch(tmp_path / "2026-12-02" / "a.json.gz")
    first = touch(tmp_path / "2026-12-01" / "b.json.gz")
    touch(tmp_path / "2026-12-01" / "c.json.gz.tmp")

    assert list_history_files(tmp_path) == [first, second]


def test_live_files_are_sorted_by_time_across_parks(tmp_path):
    later = touch(tmp_path / "2026" / "11" / "05" / "a-park" / "20261105T000000Z.json.gz")
    earlier = touch(tmp_path / "2026" / "11" / "04" / "b-park" / "20261104T000000Z.json.gz")
    touch(tmp_path / "2026" / "11" / "04" / "b-park" / "20261104T000500Z.json.gz.tmp")

    assert list_live_files(tmp_path) == [earlier, later]


def test_missing_directory_gives_no_files(tmp_path):
    assert list_history_files(tmp_path / "nope") == []
    assert list_live_files(tmp_path / "nope") == []


def test_live_collected_at_comes_from_file_name(tmp_path):
    path = raw_path(tmp_path, PARK, WHEN)

    assert live_collected_at(path) == WHEN


def test_live_collected_at_rejects_other_names(tmp_path):
    with pytest.raises(RawFileError, match="notes.json.gz"):
        live_collected_at(tmp_path / "notes.json.gz")
