"""Raw zone: store API responses as gzip files, exactly as received."""
import gzip
import os
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

STAMP_FORMAT = "%Y%m%dT%H%M%SZ"


class RawFileError(Exception):
    """Raised when a raw file cannot be read or is not named as expected."""


def raw_path(base_dir, park_id, collected_at):
    if collected_at.utcoffset() != timedelta(0):
        raise ValueError(f"collected_at must be UTC, got {collected_at!r}")
    return (
        base_dir
        / collected_at.strftime("%Y")
        / collected_at.strftime("%m")
        / collected_at.strftime("%d")
        / park_id
        / f"{collected_at.strftime(STAMP_FORMAT)}.json.gz"
    )


def save_raw(base_dir, result):
    path = raw_path(Path(base_dir), result.park_id, result.collected_at)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(gzip.compress(result.content))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return path


def read_raw(path):
    try:
        return gzip.decompress(Path(path).read_bytes())
    except (OSError, EOFError, zlib.error) as exc:
        raise RawFileError(f"cannot read {path}: {exc}") from exc


def list_history_files(base_dir):
    """<base>/<park day>/<park>.json.gz, oldest day first."""
    return sorted(Path(base_dir).glob("*/*.json.gz"))


def list_live_files(base_dir):
    """<base>/<Y>/<m>/<d>/<park>/<stamp>.json.gz, oldest first."""
    return sorted(Path(base_dir).glob("*/*/*/*/*.json.gz"), key=lambda p: (p.name, p))


def live_collected_at(path):
    name = Path(path).name
    try:
        stamp = datetime.strptime(name, f"{STAMP_FORMAT}.json.gz")
    except ValueError as exc:
        raise RawFileError(f"no collection time in file name: {path}") from exc
    return stamp.replace(tzinfo=timezone.utc)
