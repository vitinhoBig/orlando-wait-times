"""The load command, run against the test database on invented files."""
import gzip
import json
import logging

from src.load_main import main, run

PARK = "00000000-0000-0000-0000-00000000000a"
RIDE = "00000000-0000-0000-0000-000000000001"


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def history_file(data_dir, day, wait=25):
    body = {
        "id": PARK,
        "range": {"from": day, "to": day},
        "entities": [
            {
                "id": RIDE,
                "name": "Test Coaster",
                "entityType": "ATTRACTION",
                "history": [
                    {
                        "time": f"{day}T17:00:00Z",
                        "status": "OPERATING",
                        "queue": {"STANDBY": {"waitTime": wait}},
                    }
                ],
            }
        ],
    }
    write(data_dir / "raw_history" / day / f"{PARK}.json.gz", gzip.compress(json.dumps(body).encode()))


def live_file(data_dir):
    body = {
        "id": PARK,
        "liveData": [
            {"id": RIDE, "name": "Test Coaster", "entityType": "ATTRACTION", "status": "CLOSED"}
        ],
    }
    path = data_dir / "raw" / "2026" / "12" / "20" / PARK / "20261220T170000Z.json.gz"
    write(path, gzip.compress(json.dumps(body).encode()))


def count(conn, table):
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_run_loads_history_and_live(db, tmp_path, caplog):
    history_file(tmp_path, "2026-12-20")
    live_file(tmp_path)

    with caplog.at_level(logging.INFO):
        assert run(db, tmp_path) == 0

    assert count(db, "history_states") == 1
    assert count(db, "live_states") == 1
    assert "history: files=1 inserted=1 updated=0 skipped_openings=0" in caplog.text
    assert "live: files=1 inserted=1 updated=0" in caplog.text
    assert "failed_files=0" in caplog.text


def test_second_run_reports_no_changes(db, tmp_path, caplog):
    history_file(tmp_path, "2026-12-20")
    live_file(tmp_path)
    run(db, tmp_path)

    with caplog.at_level(logging.INFO):
        caplog.clear()
        assert run(db, tmp_path) == 0

    assert "history: files=1 inserted=0 updated=0" in caplog.text
    assert "live: files=1 inserted=0 updated=0" in caplog.text


def test_bad_files_are_reported_and_others_load(db, tmp_path, caplog):
    write(tmp_path / "raw_history" / "2026-12-18" / "corrupt.json.gz", b"not gzip")
    write(tmp_path / "raw_history" / "2026-12-19" / "error.json.gz", gzip.compress(b"{}"))
    history_file(tmp_path, "2026-12-20", wait=2**40)  # the database rejects it
    history_file(tmp_path, "2026-12-21")
    write(tmp_path / "raw" / "2026" / "12" / "20" / PARK / "notes.json.gz", gzip.compress(b"{}"))

    with caplog.at_level(logging.INFO):
        assert run(db, tmp_path) == 1

    assert count(db, "history_states") == 1
    assert "failed_files=4" in caplog.text
    for name in ("corrupt.json.gz", "error.json.gz", "2026-12-20", "notes.json.gz"):
        assert name in caplog.text


def test_no_files_exits_non_zero(db, tmp_path, caplog):
    assert run(db, tmp_path) == 1

    assert "no files" in caplog.text


def test_main_without_database_url_exits_non_zero(monkeypatch, caplog):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert main() == 1
    assert "DATABASE_URL" in caplog.text


def test_main_does_not_log_the_url_when_it_cannot_connect(monkeypatch, caplog):
    monkeypatch.setenv("DATABASE_URL", "postgresql://someone:hunter2@127.0.0.1:1/nowhere")

    assert main() == 1
    assert "cannot connect" in caplog.text
    assert "hunter2" not in caplog.text
