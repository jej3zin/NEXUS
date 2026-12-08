"""Managed Developer admission uses disposable application and security stores."""
from contextlib import closing
import fcntl
import os
import sqlite3

import pytest

from nexus.agent_controls import AgentControls
from nexus.developer_access import managed_operation, ACTION, READ_ACTION, RECORD_ACTION
from nexus.developer import DeveloperStore
from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_storage import provision_guardian, open_guardian
from nexus.schema import initialize_schema

SHA = "a" * 40
OWNER = Policy(allowed=frozenset({"guardian.stop", "guardian.resume"}))
DEVELOPER = Policy(allowed=frozenset({ACTION}))


@pytest.fixture
def profile(tmp_path, monkeypatch):
    base = tmp_path / "nexus"
    managed = base / "managed"
    state = managed / "state" / SHA
    root = state / "nexus/foundation"
    release = managed / "releases" / SHA
    security = base / "security"
    root.mkdir(parents=True, mode=0o700)
    release.mkdir(parents=True, mode=0o700)
    security.mkdir(mode=0o700)
    for path in (managed, managed / "state", state, root.parent, root,
                 managed / "releases", release):
        path.chmod(0o700)
    (release / "approved-release").write_text(SHA + "\n")
    (release / "approved-release").chmod(0o600)
    (managed / "current").symlink_to("releases/" + SHA)
    db = root / "nexus.db"
    initialize_schema(db)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE guardian_state SET stopped=1")
    owner = provision_guardian(security, db, OWNER, confirmed_quiesced=True)
    owner.set_stopped(False)
    worker = open_guardian(security, DEVELOPER)
    monkeypatch.setenv("NEXUS_MANAGED_RELEASE", SHA)
    monkeypatch.setenv("NEXUS_GUARDIAN_ROOT", str(security))
    monkeypatch.setenv("XDG_DATA_HOME", str(state))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    return root, managed, owner, worker


def test_managed_operation_uses_separate_security_and_data(profile):
    root, _, owner, worker = profile
    with managed_operation(root, worker) as check:
        check()
        store = DeveloperStore(root / "nexus.db")
        key = store.create("issue", "Fixture", "Local record")
        assert store.list()[0]["id"] == key
        check()
    with pytest.raises(PermissionError, match="revoked"):
        check()
    with closing(sqlite3.connect(owner.path)) as conn:
        names = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_schema WHERE type='table'")}
        assert names == {"guardian_state", "guardian_audit"}
    with closing(sqlite3.connect(root / "nexus.db")) as conn:
        assert conn.execute("SELECT stopped FROM guardian_state").fetchone() == (1,)


@pytest.mark.parametrize("change", ["stop", "stop_resume", "agent", "area", "disable_enable",
                                   "pending", "pointer"])
def test_managed_operation_rejects_revocation(profile, change):
    root, managed, owner, worker = profile
    controls = AgentControls(root / "nexus.db")
    with pytest.raises(PermissionError):
        with managed_operation(root, worker) as check:
            if change in ("stop", "stop_resume"):
                owner.set_stopped(True)
                if change == "stop_resume":
                    owner.set_stopped(False)
            elif change == "agent":
                controls.set("agent", "developer", False)
            elif change == "area":
                controls.set("area", "coding", False)
            elif change == "disable_enable":
                controls.set("agent", "developer", False)
                controls.set("agent", "developer", True)
            elif change == "pending":
                (managed / "pending-install.json").touch()
            else:
                (managed / "current").unlink()
                (managed / "current").symlink_to("releases/" + "b" * 40)
            check()


def test_managed_operation_blocks_snapshot_lease(profile):
    root, _, _, worker = profile
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with managed_operation(root, worker) as check:
            with pytest.raises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            check()
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            with managed_operation(root, worker):
                pytest.fail("Active snapshot permitted Developer")
    finally:
        os.close(fd)


def test_managed_operation_denies_legacy_guardian(profile):
    root, _, _, _ = profile
    legacy = RuntimeGuardian(root / "nexus.db", DEVELOPER)
    with pytest.raises(PermissionError, match="independent Guardian"):
        with managed_operation(root, legacy):
            pytest.fail("Embedded Guardian accepted")


def test_managed_operation_requires_execute_policy(profile):
    root, _, owner, _ = profile
    worker = open_guardian(owner.path.parent, Policy())
    with pytest.raises(PermissionError):
        with managed_operation(root, worker):
            pytest.fail("Unauthorized Developer accepted")


def test_managed_operation_refuses_disabled_agent_at_entry(profile):
    root, _, _, worker = profile
    AgentControls(root / "nexus.db").set("agent", "developer", False)
    with pytest.raises(PermissionError):
        with managed_operation(root, worker):
            pytest.fail("Disabled Developer accepted")


@pytest.mark.parametrize("action", [ACTION, READ_ACTION, RECORD_ACTION])
@pytest.mark.parametrize("replacement", ["deny", "approval_required"])
def test_managed_operation_rechecks_policy_after_availability_read(profile, monkeypatch,
                                                                  action, replacement):
    root, _, _, worker = profile
    worker.policy = Policy(allowed=frozenset({action}))
    original = AgentControls.ticket
    epoch = worker.epoch
    with pytest.raises(PermissionError):
        with managed_operation(root, worker, action=action) as check:
            def changed(self, agent, db=None):
                result = original(self, agent, db)
                worker.policy = (Policy() if replacement == "deny" else
                                 Policy(approval_required=frozenset({action})))
                assert worker.epoch == epoch
                return result
            monkeypatch.setattr(AgentControls, "ticket", changed)
            check()
            pytest.fail("Revoked Developer policy accepted after availability read")
