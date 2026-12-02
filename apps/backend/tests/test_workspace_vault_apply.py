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


def test_apply_rollback_when_checkpoint_capacity_or_desktop_limit_is_exceeded(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        note = {"id": str(uuid4()), "title": "Nota", "markdown": "Original"}
        assert client.put(NOTES, json={"expected_revision": 0, "items": [note]}).status_code == 200
        exported = client.post(BASE + "export", json={**note, "confirmed": True}).json()
        path = Path(exported["directory"]) / exported["filename"]
        base = hashlib.sha256(path.read_bytes()).hexdigest()

        def payload(text):
            path.write_text("# Nota\n\n" + text, encoding="utf-8")
            return {"id": note["id"], "base_digest": base, "confirmed": True,
                    "expected_revision": 1, "expected_digest": hashlib.sha256(path.read_bytes()).hexdigest()}

        assert client.post(BASE + "apply", json=payload("😀" * 4001)).status_code == 422
        monkeypatch.setattr("nexus.workspace_api.MAX_CHECKPOINTS", 0)
        assert client.post(BASE + "apply", json=payload("Alteração")).status_code == 409
        assert client.get(NOTES).json() == {"revision": 1, "items": [note]}
        assert client.post(BASE + "history", json={**note, "confirmed": True}).json()["exports"][0]["checkpoints"] == []


def test_sync_schema_eight_upgrade_preserves_exports(tmp_path):
    import sqlite3
    from contextlib import closing
    from nexus.schema import initialize_schema, check_schema

    path = tmp_path / "nexus.db"
    initialize_schema(path)
    raw = b"# Nota\n\nOriginal"
    base = hashlib.sha256(raw).hexdigest()
    note_id = str(uuid4())
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE workspace_vault_sync")
        db.execute("UPDATE schema_version SET version=8")
        db.execute("INSERT INTO workspace_vault_exports VALUES (?,?,?,?)", (note_id, base, raw, "2026-11-30"))
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT original FROM workspace_vault_exports").fetchone() == (raw,)
        assert db.execute("SELECT count(*) FROM workspace_vault_sync").fetchone() == (0,)
