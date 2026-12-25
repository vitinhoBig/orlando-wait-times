"""Raw zone: store API responses as gzip files, exactly as received."""
import gzip
import os
from datetime import timedelta
from pathlib import Path


def raw_path(base_dir, park_id, collected_at):
    if collected_at.utcoffset() != timedelta(0):
        raise ValueError(f"collected_at must be UTC, got {collected_at!r}")
    return (
        base_dir
        / collected_at.strftime("%Y")
        / collected_at.strftime("%m")
        / collected_at.strftime("%d")
        / park_id
        / f"{collected_at.strftime('%Y%m%dT%H%M%SZ')}.json.gz"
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