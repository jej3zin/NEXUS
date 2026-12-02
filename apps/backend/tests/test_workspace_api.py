from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from nexus.main import app


def test_workspace_export_is_authorized_atomic_and_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        path = "/api/v1/workspace/vault/export"
        payload = {"id": str(uuid4()), "title": "Nota", "markdown": "## Conteúdo", "confirmed": True}
        assert client.post(path, json=payload).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.post(path, json={**payload, "confirmed": False}).status_code == 403
        assert client.post(path, json={**payload, "title": "Nota\nquebrada"}).status_code == 422
        response = client.post(path, json=payload)
        assert response.status_code == 200
        body = response.json()
        exported = Path(body["directory"]) / body["filename"]
        assert exported.read_text() == "# Nota\n\n## Conteúdo"
        assert exported.stat().st_mode & 0o777 == 0o600
        exported.write_text("editado no vault")
        assert client.post(path, json=payload).status_code == 409
        assert exported.read_text() == "editado no vault"
        assert list(exported.parent.iterdir()) == [exported]
        app.state.core.guardian.set_stopped(True)
        assert client.post(path, json={**payload, "id": str(uuid4())}).status_code == 403
        assert list(exported.parent.iterdir()) == [exported]


def test_workspace_export_rejects_vault_symlink(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    outside = tmp_path / "outside"
    outside.mkdir()
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        (app.state.db.parent / "Vault").symlink_to(outside, target_is_directory=True)
        response = client.post("/api/v1/workspace/vault/export", json={
            "id": str(uuid4()), "title": "Nota", "markdown": "conteúdo", "confirmed": True,
        })
        assert response.status_code == 503
        assert list(outside.iterdir()) == []


def test_workspace_previews_only_the_matching_export(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        preview = "/api/v1/workspace/vault/preview"
        payload = {"id": str(uuid4()), "title": "Nota", "markdown": "Original", "confirmed": True}
        assert client.post(preview, json=payload).status_code == 404
        response = client.post("/api/v1/workspace/vault/export", json=payload)
        exported = Path(response.json()["directory"]) / response.json()["filename"]
        assert client.post(preview, json=payload).json()["changed"] is False

        exported.write_bytes("# Revisada\r\n\r\nTexto do vault".encode())
        assert client.post(preview, json=payload).json() == {
            "title": "Revisada", "markdown": "Texto do vault", "changed": True,
        }
        assert client.post(preview, json={**payload, "markdown": "Alteração local"}).status_code == 404
        assert client.post(preview, json={**payload, "confirmed": False}).status_code == 403
        exported.write_text("# Nota\n\n" + "x" * 8001)
        assert client.post(preview, json=payload).status_code == 422

        exported.unlink()
        outside = tmp_path / "outside.md"
        outside.write_text("# Nota\n\nFora do vault")
        exported.symlink_to(outside)
        assert client.post(preview, json=payload).status_code == 422

        app.state.core.guardian.set_stopped(True)
        assert client.post(preview, json=payload).status_code == 403
