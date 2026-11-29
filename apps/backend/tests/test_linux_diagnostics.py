import os

from fastapi.testclient import TestClient
import pytest

from nexus import resources_api
from nexus.linux_diagnostics import inventory
from nexus.main import app

ROUTE = "/api/v1/resources/linux-diagnostics"


def test_inventory_does_not_follow_symlinks(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    secret = tmp_path / "private"
    secret.write_text("private contents")
    (root / "nexus.db").symlink_to(secret)
    (root / "Vault").symlink_to(tmp_path, target_is_directory=True)

    result = inventory(root)
    assert result["data"] == {"database": False, "vault": False}
    assert set(result["tools"]) == {"ollama", "nvidia-smi", "bwrap"}
    assert "private" not in str(result)

    alias = tmp_path / "alias"
    alias.symlink_to(root, target_is_directory=True)
    with pytest.raises(OSError):
        inventory(alias)


def test_diagnostics_requires_authentication_and_guardian(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(ROUTE).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token

        response = client.get(ROUTE)
        assert response.status_code == 200
        payload = response.json()
        assert payload["backend_pid"] == os.getpid()
        assert payload["data"] == {"database": True, "vault": False}
        assert str(tmp_path) not in response.text

        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.get(ROUTE).status_code == 403


def test_diagnostics_discards_result_if_revoked_in_flight(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))

    def revoke(root):
        guardian = app.state.core.guardian
        guardian.set_stopped(True)
        guardian.set_stopped(False)
        return {"unexpected": str(root)}

    monkeypatch.setattr(resources_api, "inventory", revoke)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(ROUTE).json() == {"detail": "Diagnostics revoked"}
