from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3

from fastapi.testclient import TestClient

from nexus.database_backup import copy_database
from nexus.main import app
from nexus.schema import initialize_schema, check_schema

BASE = "/api/v1/workspace/collections/"
NOTE = {"id": "legacy-id", "title": "Nota", "markdown": "Texto", "revisions": [
    {"title": "Anterior", "markdown": "Versão", "savedAt": "2026-11-30T10:00:00.000Z"}
], "projectId": "project", "taskKey": "task", "tags": "nexus"}
DECISION = {"id": "decision", "title": "Decisão", "rationale": "Motivo"}
TABLE = {"id": "table", "name": "Tabela", "columns": [
    {"name": "Texto", "type": "text"}, {"name": "Número", "type": "number"},
    {"name": "Pronto", "type": "boolean"}
], "rows": [{"id": "row", "cells": ["A", 1.5, False]}]}


def auth(client):
    client.headers["Authorization"] = "Bearer " + app.state.token


def test_workspace_sqlite_persistence_and_backup(tmp_path, monkeypatch):
    source = tmp_path / "original"
    monkeypatch.setenv("XDG_DATA_HOME", str(source))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(BASE + "notes").status_code == 401
        auth(client)
        for name, item in (("notes", NOTE), ("decisions", DECISION), ("tables", TABLE)):
            assert client.get(BASE + name).json() == {"revision": 0, "items": []}
            response = client.put(BASE + name, json={"expected_revision": 0, "items": [item]})
            assert response.status_code == 200
            assert response.json() == {"revision": 1, "items": [item]}
            assert client.put(BASE + name, json={"expected_revision": 0, "items": []}).status_code == 409
    target = tmp_path / "restored" / "nexus" / "foundation" / "nexus.db"
    target.parent.mkdir(parents=True)
    copy_database(source / "nexus/foundation/nexus.db", target)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "restored"))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        auth(client)
        for name, item in (("notes", NOTE), ("decisions", DECISION), ("tables", TABLE)):
            assert client.get(BASE + name).json() == {"revision": 1, "items": [item]}
        actions = {event["action"] for event in app.state.core.guardian.audit()}
        assert "workspace.read" in actions
        app.state.core.guardian.set_stopped(True)
        assert client.get(BASE + "notes").status_code == 403
        assert client.put(BASE + "notes", json={"expected_revision": 1, "items": []}).status_code == 403


def test_workspace_rejects_bad_types_duplicates_and_stale_writes(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        auth(client)
        assert client.get(BASE + "unknown").status_code == 422
        for name, items in (
            ("notes", [NOTE, NOTE]),
            ("notes", [{**NOTE, "id": ""}]),
            ("notes", [{**NOTE, "projectId": ""}]),
            ("notes", [{**NOTE, "markdown": "a" * 8001}]),
            ("decisions", [{**DECISION, "title": " "}]),
            ("tables", [{**TABLE, "rows": [{"id": "row", "cells": ["A", True, False]}]}]),
            ("tables", [{**TABLE, "rows": [{"id": "row", "cells": ["A", 1, "false"]}]}]),
        ):
            assert client.put(BASE + name, json={"expected_revision": 0, "items": items}).status_code == 422
            assert client.get(BASE + name).json() == {"revision": 0, "items": []}
        assert client.put(BASE + "notes", json={"expected_revision": True, "items": []}).status_code == 422
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda title: client.put(BASE + "notes", json={
                    "expected_revision": 0, "items": [{**NOTE, "title": title}]
                }).status_code, ["one", "two"]
            ))
        assert sorted(results) == [200, 409]
        assert client.get(BASE + "notes").json()["revision"] == 1


def test_workspace_migration_from_schema_six_preserves_data(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE workspace_collections")
        db.execute("UPDATE schema_version SET version=6")
        db.execute("INSERT INTO memories VALUES ('existing','keep','manual','2026-11-30')")
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT content FROM memories WHERE id='existing'").fetchone() == ("keep",)
        assert db.execute("SELECT count(*) FROM workspace_collections").fetchone() == (0,)


def test_workspace_rejects_desktop_incompatible_unicode_and_lossy_integers(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        auth(client)
        for name, items in (
            ("notes", [{**NOTE, "title": "😀" * 51}]),
            ("notes", [{**NOTE, "markdown": "😀" * 4001}]),
            ("notes", [{**NOTE, "tags": "😀" * 121}]),
            ("decisions", [{**DECISION, "rationale": "😀" * 1001}]),
            ("tables", [{**TABLE, "name": "😀" * 31}]),
            ("tables", [{**TABLE, "rows": [{"id": "row", "cells": ["A", 9007199254740993, False]}]}]),
        ):
            assert client.put(BASE + name, json={"expected_revision": 0, "items": items}).status_code == 422
            assert client.get(BASE + name).json() == {"revision": 0, "items": []}
        assert client.put(BASE + "notes", json={"expected_revision": 0, "items": [{**NOTE, "title": "😀" * 50}]}).status_code == 200
