from pathlib import Path
from uuid import uuid4
from fastapi.testclient import TestClient
from nexus.main import app

BASE = "/api/v1/workspace/vault/"
COLLECTION = "/api/v1/workspace/collections/notes"


def test_scan_reports_actual_saved_state_without_writing_files(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.post(BASE + "scan", json={"confirmed": True}).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.post(BASE + "scan", json={"confirmed": False}).status_code == 403
        assert client.post(BASE + "scan", json={"confirmed": True, "cursor": "../escape"}).status_code == 422
        assert client.post(BASE + "scan", json={"confirmed": True}).json() == {"entries": [], "next_cursor": None}
        notes = [{"id": str(uuid4()), "title": f"Nota {n}", "markdown": "Original"} for n in range(6)]
        paths = []
        for note in notes:
            response = client.post(BASE + "export", json={**note, "confirmed": True})
            assert response.status_code == 200
            paths.append(Path(response.json()["directory"]) / response.json()["filename"])
        current = notes[:5]
        current[1] = {**current[1], "markdown": "Local"}
        current[3] = {**current[3], "markdown": "Local"}
        assert client.put(COLLECTION, json={"expected_revision": 0, "items": current}).status_code == 200
        paths[2].write_text("# Nota 2\n\nExternal")
        paths[3].write_text("# Nota 3\n\nExternal")
        paths[4].unlink()
        before = {p.name: p.read_bytes() for p in paths if p.exists()}
        result = client.post(BASE + "scan", json={"confirmed": True})
        assert result.status_code == 200
        assert result.json()["next_cursor"] is None
        assert {entry["id"]: entry["status"] for entry in result.json()["entries"]} == dict(zip(
            [note["id"] for note in notes],
            ["unchanged", "local_changed", "external_changed", "conflict", "missing", "orphan"],
        ))
        assert all("markdown" not in entry and "external" not in entry for entry in result.json()["entries"])
        assert {p.name: p.read_bytes() for p in paths if p.exists()} == before
        assert client.get(COLLECTION).json()["revision"] == 1
        app.state.core.guardian.set_stopped(True)
        assert client.post(BASE + "scan", json={"confirmed": True}).status_code == 403


def test_scan_pagination_does_not_skip_or_repeat_exports(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr("nexus.workspace_api.SCAN_PAGE", 2)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        for n in range(5):
            assert client.post(BASE + "export", json={
                "id": str(uuid4()), "title": str(n), "markdown": "text", "confirmed": True
            }).status_code == 200
        cursor = ""
        seen = []
        for size in (2, 2, 1):
            response = client.post(BASE + "scan", json={"confirmed": True, "cursor": cursor})
            assert response.status_code == 200
            page = response.json()
            assert len(page["entries"]) == size
            seen.extend(entry["id"] for entry in page["entries"])
            cursor = page["next_cursor"]
        assert cursor is None
        assert len(set(seen)) == 5
        assert seen == sorted(seen)
