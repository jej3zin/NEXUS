"""Unit integration of the concrete adapter with real release/state integrity."""
import sys
from pathlib import Path
import sqlite3
from contextlib import closing

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts/local-ci"
sys.path.insert(0, str(SCRIPTS))
import managed_runtime as m
from release_integrity import tree_digest
from nexus.guardian import Policy
from nexus.guardian_storage import provision_guardian
from nexus.schema import initialize_schema
from nexus.local_update_install import ACTION, Installer
from nexus.local_update_guardian import scope
from nexus.local_update_policy import Candidate, Evidence, REQUIRED_CHECKS
from nexus.local_update_release import selected, switch_release
from nexus.local_update_journal import UpdateJournal
from nexus.local_update_state import DATABASE

C = Candidate("a" * 40, "b" * 40)


@pytest.fixture
def managed(tmp_path, monkeypatch):
    root, security = tmp_path / "managed", tmp_path / "security"
    for path in (root, security, root / "releases", root / "approvals", root / "state"):
        path.mkdir(mode=0o700)
    for sha in (C.base_sha, C.head_sha):
        release = root / "releases" / sha
        release.mkdir(mode=0o700)
        for name, value in (("approved-release", sha + "\n"), ("release-format", "nexus-local-release-v1\n")):
            path = release / name
            path.write_text(value)
            path.chmod(0o600)
        path = root / "approvals" / (sha + ".sha256")
        path.write_text(tree_digest(release) + "\n")
        path.chmod(0o600)
    source = root / "state" / C.base_sha
    for path in (source, source / "nexus", source / "nexus/foundation"):
        path.mkdir(mode=0o700)
    initialize_schema(source / DATABASE)
    with closing(sqlite3.connect(source / DATABASE)) as db, db:
        db.execute("CREATE TABLE sample (value TEXT)")
        db.execute("INSERT INTO sample VALUES ('original')")
    (source / DATABASE).chmod(0o600)
    (root / "current").symlink_to("releases/" + C.base_sha)
    guardian = provision_guardian(security, source / DATABASE, Policy(
        allowed=frozenset({"guardian.stop", "guardian.resume"}),
        approval_required=frozenset({ACTION})), confirmed_quiesced=True)
    guardian.set_stopped(False)
    calls = []
    monkeypatch.setattr(m.services, "stop", lambda: calls.append("stop"))
    monkeypatch.setattr(m.services, "require_inactive", lambda unit: None)
    def probe(root, release, state, sha, check):
        check()
        assert (state / DATABASE).is_file()
        calls.append(("probe", sha))
    monkeypatch.setattr(m, "isolated_probe", probe)
    def publish(root, security, **kwargs):
        assert not (root / "pending-install.json").exists()
        assert kwargs["expected_sha"] == selected(root)
        calls.append(("publish", selected(root)))
    monkeypatch.setattr(m.services, "start_locked", publish)
    journal = UpdateJournal(tmp_path / "events.db")
    runtime = m.ManagedRuntime(root, security, guardian=guardian, desktop=False)
    installer = Installer(root, guardian, runtime, journal)
    return installer, guardian, runtime, calls


def install(installer, guardian):
    installer.install(C, Evidence(C, REQUIRED_CHECKS), guardian.approve(ACTION, scope(C)))


def test_concrete_adapter_success(managed):
    installer, guardian, runtime, calls = managed
    install(installer, guardian)
    assert selected(installer.root) == C.head_sha
    assert calls[-2:] == [("probe", C.head_sha), ("publish", C.head_sha)]
    assert installer.journal.recent()[0]["event"] == "deployed"
    with closing(sqlite3.connect(installer.root / "state" / C.head_sha / DATABASE)) as db:
        assert db.execute("SELECT value FROM sample").fetchone() == ("original",)


def test_concrete_adapter_failed_probe_rolls_back(managed, monkeypatch):
    installer, guardian, runtime, calls = managed
    original = m.isolated_probe
    def fail(root, release, state, sha, check):
        if sha == C.head_sha:
            raise RuntimeError("unhealthy candidate")
        original(root, release, state, sha, check)
    monkeypatch.setattr(m, "isolated_probe", fail)
    with pytest.raises(RuntimeError, match="unhealthy"):
        install(installer, guardian)
    assert selected(installer.root) == C.base_sha
    assert calls[-2:] == [("probe", C.base_sha), ("publish", C.base_sha)]
    assert (installer.root / "state" / C.head_sha / DATABASE).exists()


def test_concrete_recovery_after_guardian_stop(managed):
    installer, guardian, runtime, calls = managed
    installer._mark(C, guardian.stop_generation())
    switch_release(installer.root, C.base_sha, C.head_sha)
    guardian.set_stopped(True)
    assert installer.recover_interrupted()
    assert selected(installer.root) == C.base_sha
    assert not installer.pending.exists()
    assert guardian.status()["stopped"]
    assert all(not isinstance(item, tuple) for item in calls)


def test_unverified_publication_refused(managed):
    installer, guardian, runtime, calls = managed
    with pytest.raises(PermissionError, match="Unverified"):
        runtime.publish(C.base_sha)
    assert not calls


def test_changed_approved_release_rejected(managed):
    installer, guardian, runtime, calls = managed
    release = installer.root / "releases" / C.head_sha
    (release / "unexpected").write_text("modified")
    with pytest.raises(PermissionError, match="integrity"):
        install(installer, guardian)
    assert selected(installer.root) == C.base_sha
    assert ("publish", C.head_sha) not in calls


def test_runtime_rejects_revoked_generation(managed):
    installer, guardian, runtime, calls = managed
    guardian.set_stopped(True)
    guardian.set_stopped(False)
    with pytest.raises(PermissionError, match="revoked"):
        runtime.check()
    assert not calls


@pytest.mark.parametrize("policy", ["allow", "deny"])
def test_runtime_rejects_changed_install_policy(managed, policy):
    installer, guardian, runtime, calls = managed
    before = guardian.epoch
    with guardian.lock:
        guardian.policy = Policy(allowed=frozenset({ACTION}) if policy == "allow" else frozenset())
    assert guardian.epoch == before
    with pytest.raises(PermissionError, match="revoked"):
        runtime.check()
    assert not calls
