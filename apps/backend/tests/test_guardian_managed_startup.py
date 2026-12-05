"""Managed startup exercises real lifespan with disposable release/security state."""
from contextlib import closing
import sqlite3

import pytest
from fastapi.testclient import TestClient

from nexus.guardian import Policy
from nexus.guardian_storage import provision_guardian, open_guardian
from nexus.main import app
from nexus.managed_guardian import managed_identity
from nexus.schema import initialize_schema

SHA = "a"*40
POLICY = Policy(allowed=frozenset({"guardian.stop", "guardian.resume", "guardian.read"}))


@pytest.fixture
def managed(tmp_path, monkeypatch):
    base = tmp_path/"nexus"
    manager = base/"managed"
    state = manager/"state"/SHA
    root = state/"nexus"/"foundation"
    release = manager/"releases"/SHA
    security = base/"security"
    root.mkdir(parents=True, mode=0o700)
    release.mkdir(parents=True, mode=0o700)
    security.mkdir(mode=0o700)
    for path in (manager, manager/"state", state, root.parent, root, manager/"releases", release):
        path.chmod(0o700)
    marker = release/"approved-release"
    marker.write_text(SHA+"\n")
    marker.chmod(0o600)
    (manager/"current").symlink_to("releases/"+SHA)
    initialize_schema(root/"nexus.db")
    provision_guardian(security, root/"nexus.db", POLICY, confirmed_quiesced=True)
    monkeypatch.setenv("XDG_DATA_HOME", str(state))
    monkeypatch.setenv("NEXUS_MANAGED_RELEASE", SHA)
    monkeypatch.setenv("NEXUS_GUARDIAN_ROOT", str(security))
    monkeypatch.delenv("NEXUS_SESSION_MODE", raising=False)
    return root, security, manager


def test_managed_startup_uses_provisioned_guardian(managed):
    root, security, _ = managed
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer "+app.state.token
        guardian = app.state.core.guardian
        assert guardian.shared_control and guardian.path == security/"guardian.db"
        assert app.state.session_mode == "offline"
        assert client.get("/health").json()["release_sha"] == SHA
        assert client.get("/api/v1/resources/status").status_code == 403
        assert client.post("/api/v1/guardian/resume").json() == {"stopped": False}
        assert client.get("/api/v1/resources/database-check").status_code == 200
        peer = open_guardian(security, POLICY)
        peer.set_stopped(True)
        assert client.get("/api/v1/resources/database-check").status_code == 403
        peer.set_stopped(False)
        assert client.get("/api/v1/resources/database-check").status_code == 200
        with closing(sqlite3.connect(root/"nexus.db")) as db:
            assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (1,)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert app.state.core.guardian.shared_control
        assert not app.state.core.guardian.status()["stopped"]


@pytest.mark.parametrize("missing", ["NEXUS_MANAGED_RELEASE", "NEXUS_GUARDIAN_ROOT", "both"])
def test_missing_identity_never_falls_back(managed, monkeypatch, missing):
    root, _, _ = managed
    for key in ("NEXUS_MANAGED_RELEASE", "NEXUS_GUARDIAN_ROOT") if missing == "both" else (missing,):
        monkeypatch.delenv(key)
    with pytest.raises(PermissionError):
        with TestClient(app):
            pytest.fail("Managed startup fell back")
    assert not (root/"api-token").exists()


@pytest.mark.parametrize("kind", ["sha", "private", "security", "pointer", "pending", "approval"])
def test_inconsistent_managed_identity_rejected(managed, monkeypatch, kind):
    root, security, manager = managed
    if kind == "sha":
        monkeypatch.setenv("NEXUS_MANAGED_RELEASE", "b"*40)
    elif kind == "private":
        monkeypatch.setenv("NEXUS_SESSION_MODE", "private")
    elif kind == "security":
        monkeypatch.setenv("NEXUS_GUARDIAN_ROOT", str(root))
    elif kind == "pointer":
        (manager/"current").unlink()
        (manager/"current").symlink_to("releases/"+"b"*40)
    elif kind == "pending":
        (manager/"pending-install.json").touch()
    else:
        (manager/"releases"/SHA/"approved-release").write_text("b"*40+"\n")
    with pytest.raises(PermissionError):
        managed_identity(root)


def test_missing_store_and_incomplete_marker_rejected(managed):
    root, security, _ = managed
    (security/"migration.lock").write_bytes(b"")
    with pytest.raises(PermissionError):
        managed_identity(root)
    (security/"migration.lock").write_bytes(b"1")
    (security/"guardian.db").unlink()
    with pytest.raises(FileNotFoundError):
        managed_identity(root)
    assert not (security/"guardian.db").exists()


def test_corrupt_store_never_uses_legacy_state(managed):
    root, security, _ = managed
    original = (root/"nexus.db").read_bytes()
    (security/"guardian.db").write_bytes(b"broken")
    with pytest.raises(sqlite3.DatabaseError):
        with TestClient(app):
            pytest.fail("Corrupt security accepted")
    assert (root/"nexus.db").read_bytes() == original


def test_normal_profile_does_not_expose_managed_release(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.delenv("NEXUS_MANAGED_RELEASE", raising=False)
    monkeypatch.delenv("NEXUS_GUARDIAN_ROOT", raising=False)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer "+app.state.token
        assert not app.state.core.guardian.shared_control
        assert "release_sha" not in client.get("/health").json()
