import hashlib
from pathlib import Path
from uuid import uuid4
from fastapi.testclient import TestClient
from nexus.main import app

BASE = "/api/v1/workspace/vault/"
NOTES = "/api/v1/workspace/collections/notes"


def test_confirmed_external_apply_is_atomic_repeatable_and_conflict_safe(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        note = {"id": str(uuid4()), "title": "Original", "markdown": "Base", "tags": "nexus",
                "projectId": "project", "taskKey": "task", "memoryId": "memory", "decisionId": "decision"}
        assert client.put(NOTES, json={"expected_revision": 0, "items": [note]}).status_code == 200
        export = client.post(BASE + "export", json={k: note[k] for k in ("id","title","markdown")} | {"confirmed": True})
        assert export.status_code == 200
        path = Path(export.json()["directory"]) / export.json()["filename"]
        base = hashlib.sha256(path.read_bytes()).hexdigest()

        def change(text):
            raw = ("# Revisada\r\n\r\n" + text).encode()
            path.write_bytes(raw)
            return {"id": note["id"], "base_digest": base, "expected_digest": hashlib.sha256(raw).hexdigest(),
                    "expected_revision": client.get(NOTES).json()["revision"], "confirmed": True}

        first = change("External 1")
        assert client.post(BASE + "apply", json={**first, "confirmed": False}).status_code == 403
        assert client.post(BASE + "apply", json={**first, "expected_digest": base}).status_code == 409
        assert client.get(NOTES).json()["revision"] == 1
        before = path.read_bytes()
        applied = client.post(BASE + "apply", json=first)
        assert applied.status_code == 200
        saved = applied.json()["items"][0]
        assert applied.json()["revision"] == 2
        assert saved["markdown"] == "External 1"
        assert all(saved[key] == note[key] for key in ("id","tags","projectId","taskKey","memoryId","decisionId"))
        assert saved["revisions"][0]["markdown"] == "Base"
        assert path.read_bytes() == before
        assert client.post(BASE + "apply", json=first).status_code == 409
        assert client.post(BASE + "scan", json={"confirmed": True}).json()["entries"][0]["status"] == "unchanged"

        second = change("External 2")
        assert client.post(BASE + "scan", json={"confirmed": True}).json()["entries"][0]["status"] == "external_changed"
        assert client.post(BASE + "apply", json=second).status_code == 200
        current = client.get(NOTES).json()
        assert current["revision"] == 3
        assert current["items"][0]["revisions"][0]["markdown"] == "External 1"
        history = client.post(BASE + "history", json={"id": note["id"], "title": "Revisada", "markdown": "External 2", "confirmed": True}).json()["exports"][0]
        assert len(history["checkpoints"]) == 2

        changed = {**current["items"][0], "markdown": "Local edit"}
        assert client.put(NOTES, json={"expected_revision": 3, "items": [changed]}).status_code == 200
        third = change("External 3")
        assert client.post(BASE + "apply", json=third).status_code == 409
        assert client.get(NOTES).json()["items"][0] == changed
        assert client.post(BASE + "scan", json={"confirmed": True}).json()["entries"][0]["status"] == "conflict"
        assert len(client.post(BASE + "history", json={"id": note["id"], "title": "Revisada", "markdown": "Local edit", "confirmed": True}).json()["exports"][0]["checkpoints"]) == 2
        app.state.core.guardian.set_stopped(True)
        assert client.post(BASE + "apply", json=third).status_code == 403
