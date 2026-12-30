import json

from fastapi.testclient import TestClient

from src.api import create_app
from tests.test_extract import FakeResponse, FakeSession

PARK = "27d64dee-d85e-48dc-ad6d-8077445cd946"
URL = f"/api/parks/{PARK}/live"
DARK_NET = "349f10e3-e570-4c82-a669-47d6f77fc1c8"


def record(ride_id="a", name="Mako", wait=25):
    return {"id": ride_id, "name": name, "entityType": "ATTRACTION", "status": "OPERATING",
            "queue": {"STANDBY": {"waitTime": wait}}, "lastUpdated": "2026-12-29T14:00:00.090Z"}


def upstream(*records):
    return FakeResponse(200, json.dumps({"id": PARK, "liveData": list(records)}).encode())


def serve(tmp_path, *outcomes):
    session = FakeSession(outcomes)
    return TestClient(create_app(session, tmp_path)), session


def test_returns_rides(tmp_path):
    client, _ = serve(tmp_path, upstream(record()))
    response = client.get(URL)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"park_id", "park_name", "checked_at", "checked_age_seconds", "rides"}
    assert (body["park_id"], body["park_name"]) == (PARK, "SeaWorld Orlando")
    assert body["checked_age_seconds"] == 0
    assert body["checked_at"].endswith("Z") and "." not in body["checked_at"]
    assert body["rides"] == [{"id": "a", "name": "Mako", "status": "OPERATING", "wait_min": 25,
                              "last_changed": "2026-12-29T14:00:00Z"}]


def test_missing_wait_is_json_null(tmp_path):
    client, _ = serve(tmp_path, upstream(record(wait=None)))
    assert client.get(URL).json()["rides"][0]["wait_min"] is None


def test_attraction_on_the_not_rides_list_is_not_served(tmp_path):
    client, _ = serve(tmp_path, upstream(record(), record(DARK_NET, "The Dark Net")))
    assert [ride["name"] for ride in client.get(URL).json()["rides"]] == ["Mako"]


def test_two_requests_one_upstream_call(tmp_path):
    client, session = serve(tmp_path, upstream(record()))
    client.get(URL)
    client.get(URL)
    assert session.calls == 1


def test_other_park_is_404(tmp_path):
    client, session = serve(tmp_path)
    assert client.get("/api/parks/another-park/live").status_code == 404
    assert session.calls == 0


def test_upstream_down_is_503(tmp_path):
    client, session = serve(tmp_path, FakeResponse(500))
    response = client.get(URL)
    assert response.status_code == 503
    assert response.json() == {"detail": "Live waits are unavailable"}
    assert session.calls == 1


def test_bad_payload_is_503(tmp_path):
    client, _ = serve(tmp_path, FakeResponse(200, b"not json"))
    assert client.get(URL).status_code == 503


def test_saves_raw_response(tmp_path):
    client, _ = serve(tmp_path, upstream(record()))
    client.get(URL)
    assert len(list(tmp_path.rglob("*.json.gz"))) == 1


def test_raw_save_failure_still_returns_200(tmp_path):
    not_a_dir = tmp_path / "file"
    not_a_dir.write_text("in the way")
    client, _ = serve(not_a_dir, upstream(record()))
    assert client.get(URL).status_code == 200
