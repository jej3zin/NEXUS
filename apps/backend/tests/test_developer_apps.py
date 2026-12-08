"""Bounded external package inventory; no package manager mutations."""
import os

import pytest

from nexus import developer_apps as apps
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile

LOG = "zstd 1.5.7-1\npacman 7.1.0-1\nglibc 2.42-1\n"


@pytest.fixture
def worker(profile):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({apps.ACTION})))
    return root, owner, guardian


@pytest.fixture
def query(worker, monkeypatch):
    calls = []
    monkeypatch.setattr(apps, "database_source", lambda: (1, 2, 3, 4))
    def execute(command, parent, check, deadline, *, artifact=False):
        check()
        calls.append(command)
        assert not artifact
        assert "--unshare-all" in command and "--clearenv" in command
        assert "--bind" not in command and "--fsize=1048576" in command
        assert command[-8:] == ("/usr/bin/pacman", "--config", "/dev/null",
                                 "--dbpath", "/database", "--logfile",
                                 "/tmp/pacman.log", "-Q")
        assert command[command.index("/database/local") - 2:command.index("/database/local")] == (
            "--ro-bind", "/var/lib/pacman/local")
        assert not parent.is_relative_to(worker[0].parents[1])
        return {"exit_code": 0, "log": LOG}
    monkeypatch.setattr(apps, "_execute_command", execute)
    return calls


def invoke(worker, *, confirm=lambda scope: True):
    return apps.inventory_apps(worker[0], worker[2], confirm=confirm)


def test_inventory_sorted_and_bound_to_confirmation(worker, query):
    scopes = []
    result = invoke(worker, confirm=lambda scope: scopes.append(scope) or True)
    assert scopes == ["apps-inventory:pacman:local:read-only"]
    assert result["count"] == 3
    assert result["packages"] == [
        {"name": "glibc", "version": "2.42-1"},
        {"name": "pacman", "version": "7.1.0-1"},
        {"name": "zstd", "version": "1.5.7-1"}]
    assert result["read_only"] is True and result["network"] == "disabled"
    assert result["output_sha256"] == digest(LOG.encode())
    assert not worker[2].approvals and len(query) == 1
    assert not list(worker[0].parents[3].glob(".developer-inventory-*"))


def test_inventory_requires_fresh_confirmation(worker, query):
    invoke(worker)
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(worker, confirm=lambda scope: False)
    assert len(query) == 1


def test_inventory_rejects_busy_database_before_confirmation(worker, query, monkeypatch):
    def busy():
        raise RuntimeError("System package transaction in progress")
    monkeypatch.setattr(apps, "database_source", busy)
    with pytest.raises(RuntimeError, match="transaction"):
        invoke(worker, confirm=lambda scope: pytest.fail("busy database"))
    assert not query


def test_inventory_refuses_revoked_confirmation(worker, query):
    def revoke(scope):
        worker[1].set_stopped(True)
        worker[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        invoke(worker, confirm=revoke)
    assert not query


def test_inventory_detects_database_change_during_query(worker, query, monkeypatch):
    calls = iter([(1, 2, 3, 4), (1, 2, 3, 4), (1, 2, 9, 4)])
    monkeypatch.setattr(apps, "database_source", lambda: next(calls))
    with pytest.raises(PermissionError, match="database changed"):
        invoke(worker)
    assert len(query) == 1


def test_inventory_refuses_revocation_after_query(worker, query, monkeypatch):
    real = apps._execute_command
    def revoke(*args, **kwargs):
        result = real(*args, **kwargs)
        worker[1].set_stopped(True)
        return result
    monkeypatch.setattr(apps, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        invoke(worker)


def test_inventory_failed_query_does_not_publish(worker, query, monkeypatch):
    monkeypatch.setattr(apps, "_execute_command",
                        lambda *a, **kw: {"exit_code": 1, "log": "error\n"})
    with pytest.raises(ValueError, match="Pacman inventory failed"):
        invoke(worker)
    assert not list(worker[0].parents[3].glob(".developer-inventory-*"))


@pytest.mark.parametrize("log", ["pkg 1\npkg 2\n", "bad/name 1\n",
                                 "pkg version with spaces\n", "pkg 1\x1b\n",
                                 "pkg 1/2\n", "pkg\t1\n"])
def test_inventory_rejects_malformed_entries(log):
    with pytest.raises(ValueError):
        apps.parse_inventory(log)


def test_inventory_limits_entries_and_output(monkeypatch):
    monkeypatch.setattr(apps, "MAX_PACKAGES", 1)
    with pytest.raises(ValueError):
        apps.parse_inventory("a 1\nb 1\n")
    monkeypatch.setattr(apps, "MAX_OUTPUT", 3)
    with pytest.raises(ValueError):
        apps.parse_inventory("a 1\n")


def test_inventory_accepts_epoch_and_release_version():
    assert apps.parse_inventory("libc++ 2:21.1.0-1\n") == [
        {"name": "libc++", "version": "2:21.1.0-1"}]


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit read-only native pacman inventory gate required")
def test_real_native_system_package_inventory(worker):
    result = invoke(worker)
    # Do not print the user's package names or versions in acceptance logs.
    assert result["count"] > 0
    assert any(p["name"] == "pacman" for p in result["packages"])
    assert result["read_only"] is True
    assert result["network"] == "disabled"
    print("NATIVE DEVELOPER SYSTEM INVENTORY: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_operation_specific_policy_required(worker, query, monkeypatch, replacement, phase):
    guardian = worker[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(apps.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == apps.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(worker, confirm=confirm)
    assert not query
