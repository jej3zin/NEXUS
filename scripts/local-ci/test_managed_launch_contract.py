"""Exercise canonical launcher plans and disposable packaged security layout."""
import importlib.util
import os
from pathlib import Path
import sqlite3
import sys

import pytest

from release_integrity import tree_digest

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE/(name+".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launch = load("launch-managed")
probe = load("package-health")
SHA = "a"*40


@pytest.fixture
def layout(tmp_path):
    state, security = probe.prepare_layout(tmp_path, SHA)
    # Real isolated security provisioning, not a fake generation or grant.
    backend = HERE.parents[1]/"apps/backend"
    probe.provision_probe(sys.executable, backend, state, security, dict(os.environ))
    root = state.parents[1]
    release = root/"releases"/SHA
    python = release/"runtime/python/bin/python3.12"
    python.parent.mkdir(parents=True)
    python.write_text("fixture, never executed")
    python.chmod(0o700)
    (release/"apps/backend").mkdir(parents=True)
    desktop = release/"apps/desktop/src-tauri/target/release/nexus-desktop"
    desktop.parent.mkdir(parents=True)
    desktop.write_text("fixture, never executed")
    desktop.chmod(0o700)
    marker = release/"release-format"
    marker.write_bytes(b"nexus-local-release-v1\n")
    marker.chmod(0o600)
    approvals = root/"approvals"
    approvals.mkdir(mode=0o700)
    digest = approvals/(SHA+".sha256")
    digest.write_text(tree_digest(release)+"\n")
    digest.chmod(0o600)
    return root, security, state, release


def resume(security):
    backend = HERE.parents[1]/"apps/backend"
    import subprocess
    subprocess.run([sys.executable, "-I", "-B", "-c",
        "import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
        "from nexus.guardian_storage import open_guardian; from nexus.guardian import Policy; "
        "open_guardian(Path(sys.argv[2]),Policy(allowed=frozenset({'guardian.resume'}))).set_stopped(False)",
        str(backend), str(security)], check=True, timeout=10)


def test_provisioned_probe_starts_stopped(layout):
    root, security, _, _ = layout
    with pytest.raises(PermissionError):
        launch.launch_plan(root, security, "backend")


def test_managed_launch_environment_and_health_identity(layout, monkeypatch):
    root, security, state, release = layout
    resume(security)
    monkeypatch.setenv("NEXUS_PROFILE_LAUNCHER", "1:2")
    monkeypatch.setenv("NEXUS_SESSION_MODE", "private")
    monkeypatch.setenv("HTTPS_PROXY", "http://invalid.example")
    cwd, argv, env = launch.launch_plan(root, security, "backend")
    assert cwd == release/"apps/backend"
    assert argv[0] == str(release/"runtime/python/bin/python3.12")
    assert env["NEXUS_MANAGED_RELEASE"] == SHA
    assert env["NEXUS_GUARDIAN_ROOT"] == str(security)
    assert env["XDG_DATA_HOME"] == str(state)
    assert env["NEXUS_SESSION_MODE"] == "offline"
    assert "NEXUS_PROFILE_LAUNCHER" not in env and "HTTPS_PROXY" not in env
    cwd, argv, _ = launch.launch_plan(root, security, "desktop")
    assert cwd == release/"apps/desktop" and argv[0].endswith("/nexus-desktop")


def test_modified_release_denied(layout):
    root, security, _, release = layout
    resume(security)
    (release/"tampered").touch()
    with pytest.raises(PermissionError, match="integrity"):
        launch.launch_plan(root, security, "backend")


def test_missing_data_and_pending_block_launch(layout):
    root, security, state, _ = layout
    resume(security)
    (root/"pending-install.json").touch()
    with pytest.raises(RuntimeError):
        launch.launch_plan(root, security, "backend")
    (root/"pending-install.json").unlink()
    (state/"nexus/foundation/nexus.db").unlink()
    with pytest.raises(FileNotFoundError):
        launch.launch_plan(root, security, "backend")


def test_restored_probe_does_not_copy_credentials_or_security(tmp_path):
    restored = tmp_path/"restored"
    source = restored/"nexus/foundation"
    source.mkdir(parents=True)
    db = source/"nexus.db"
    with sqlite3.connect(db) as connection:
        connection.execute("CREATE TABLE records(value TEXT)")
        connection.execute("INSERT INTO records VALUES ('fixture')")
    db.chmod(0o600)
    (source/"api-token").write_text("never copy")
    (source/"guardian.db").write_text("never copy")
    work = tmp_path/"work"
    work.mkdir(mode=0o700)
    state, security = probe.prepare_layout(work, SHA, restored=restored)
    target = state/"nexus/foundation"
    with sqlite3.connect(target/"nexus.db") as connection:
        assert connection.execute("SELECT value FROM records").fetchall() == [("fixture",)]
    assert not (target/"api-token").exists()
    assert not (target/"guardian.db").exists()
    assert list(security.iterdir()) == []
