import hashlib
from pathlib import Path
from uuid import uuid4
from fastapi.testclient import TestClient
from nexus.main import app
from nexus.database_backup import copy_database

BASE = "/api/v1/workspace/vault/"


def test_vault_history_checkpoint_restore_and_conflicts(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "source"))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        note = {"id": str(uuid4()), "title": "Nota", "markdown": "Original", "confirmed": True}
        export = client.post(BASE + "export", json=note)
        assert export.status_code == 200
        path = Path(export.json()["directory"]) / export.json()["filename"]
        base = hashlib.sha256(path.read_bytes()).hexdigest()
        ref = {"id": note["id"], "base_digest": base, "confirmed": True}
        assert client.post(BASE + "history", json=note).json()["exports"][0]["status"] == "unchanged"
        changed = {**note, "markdown": "Local"}
        assert client.post(BASE + "history", json=changed).json()["exports"][0]["status"] == "local_changed"
        path.write_bytes(b"# Nota\r\n\r\nExternal")
        external = hashlib.sha256(path.read_bytes()).hexdigest()
        assert client.post(BASE + "history", json=note).json()["exports"][0]["status"] == "external_changed"
        assert client.post(BASE + "history", json=changed).json()["exports"][0]["status"] == "conflict"
        assert client.post(BASE + "checkpoint", json={**ref, "expected_digest": base}).status_code == 409
        assert client.post(BASE + "checkpoint", json={**ref, "expected_digest": external, "confirmed": False}).status_code == 403
        for _ in range(2):
            assert client.post(BASE + "checkpoint", json={**ref, "expected_digest": external}).status_code == 200
        assert len(client.post(BASE + "history", json=note).json()["exports"][0]["checkpoints"]) == 1
        assert client.post(BASE + "restore", json={**ref, "checkpoint_digest": base}).status_code == 409
        assert path.read_bytes() == b"# Nota\r\n\r\nExternal"
        path.unlink()
        assert client.post(BASE + "history", json=note).json()["exports"][0]["status"] == "missing"
        assert client.post(BASE + "restore", json={**ref, "checkpoint_digest": external}).status_code == 200
        assert path.read_bytes() == b"# Nota\r\n\r\nExternal"
        path.unlink()
        outside = tmp_path / "outside"
        outside.write_text("preserve")
        path.symlink_to(outside)
        assert client.post(BASE + "history", json=note).json()["exports"][0]["status"] == "invalid"
        assert client.post(BASE + "restore", json={**ref, "checkpoint_digest": external}).status_code == 409
        assert outside.read_text() == "preserve"
        app.state.core.guardian.set_stopped(True)
        assert client.post(BASE + "history", json=note).status_code == 403
        assert client.post(BASE + "restore", json={**ref, "checkpoint_digest": external}).status_code == 403
        app.state.core.guardian.set_stopped(False)

    restored = tmp_path / "restored/nexus/foundation/nexus.db"
    restored.parent.mkdir(parents=True)
    copy_database(tmp_path / "source/nexus/foundation/nexus.db", restored)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "restored"))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        item = client.post(BASE + "history", json=note).json()["exports"][0]
        assert item["status"] == "missing"
        assert item["checkpoints"][0]["digest"] == external
        response = client.post(BASE + "restore", json={**ref, "checkpoint_digest": external})
        assert response.status_code == 200
        assert (restored.parent / "Vault/NEXUS-managed" / response.json()["filename"]).read_bytes() == b"# Nota\r\n\r\nExternal"


def test_vault_checkpoint_rejects_unsafe_files(tmp_path, monkeypatch):
    import os

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        note = {"id": str(uuid4()), "title": "Nota", "markdown": "Original", "confirmed": True}
        export = client.post(BASE + "export", json=note)
        assert export.status_code == 200
        path = Path(export.json()["directory"]) / export.json()["filename"]
        base = hashlib.sha256(path.read_bytes()).hexdigest()
        ref = {"id": note["id"], "base_digest": base, "expected_digest": base, "confirmed": True}
        alias = tmp_path / "alias"
        os.link(path, alias)
        assert client.post(BASE + "checkpoint", json=ref).status_code == 422
        alias.unlink()
        path.chmod(0o666)
        assert client.post(BASE + "checkpoint", json=ref).status_code == 422
        path.chmod(0o600)
        path.write_bytes(b"# Nota\n\n\xff")
        assert client.post(BASE + "checkpoint", json=ref).status_code == 422
        path.unlink()
        os.mkfifo(path, 0o600)
        assert client.post(BASE + "checkpoint", json=ref).status_code == 422
        path.unlink()
        path.mkdir()
        assert client.post(BASE + "checkpoint", json=ref).status_code == 422
        assert client.post(BASE + "history", json=note).json()["exports"][0]["checkpoints"] == []


def test_workspace_vault_schema_seven_upgrade(tmp_path):
    from contextlib import closing
    import sqlite3
    from nexus.schema import initialize_schema, check_schema

    path = tmp_path / "nexus.db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE workspace_vault_checkpoints")
        db.execute("DROP TABLE workspace_vault_exports")
        db.execute("UPDATE schema_version SET version=7")
        db.execute("INSERT INTO workspace_collections VALUES ('notes',1,'[]','2026-11-30')")
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT revision FROM workspace_collections").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM workspace_vault_exports").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM workspace_vault_checkpoints").fetchone() == (0,)


def test_history_pagination_and_crlf_equivalence(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr("nexus.workspace_api.HISTORY_PAGE", 2)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        note = {"id": str(uuid4()), "title": "Nota", "markdown": "A\r\nB", "confirmed": True}
        export = client.post(BASE + "export", json=note)
        assert export.status_code == 200
        assert client.post(BASE + "preview", json=note).json()["changed"] is False
        assert client.post(BASE + "history", json=note).json()["exports"][0]["status"] == "unchanged"
        for n in range(4):
            assert client.post(BASE + "export", json={**note, "markdown": str(n)}).status_code == 200
        seen = []
        cursor = None
        for size in (2, 2, 1):
            result = client.post(BASE + "history", json={**note, "cursor": cursor})
            assert result.status_code == 200
            page = result.json()
            assert len(page["exports"]) == size
            seen.extend(item["base_digest"] for item in page["exports"])
            cursor = page["next_cursor"]
        assert cursor is None and len(set(seen)) == 5
        assert client.post(BASE + "history", json={**note, "cursor": "f" * 64}).status_code == 404
