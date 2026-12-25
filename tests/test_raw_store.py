import gzip 
from datetime import datetime, timedelta, timezone

import pytest

from src.extract import FetchResult
from src.raw_store import raw_path, save_raw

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