"""Supervised one-shot native application execution, including real cancellation."""
import os
from pathlib import Path
import subprocess

import pytest

from nexus import developer_install as install
from nexus import developer_run as run
from nexus import developer_sandbox as sandbox
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_native_build import compiler, make_project, invoke as build_native


def make_install(profile, tmp_path, sources=None):
    project = make_project(profile, tmp_path, sources=sources)
    build = build_native(project)
    root, owner, _, head, _ = project
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({install.INSTALL_ACTION, install.REMOVE_ACTION, run.ACTION})))
    result = install.install_native(root, guardian, "native", build["manifest_sha256"],
                                    "sample", confirm=lambda scope: True)
    return root, owner, guardian, head, result["receipt_sha256"]


@pytest.fixture
def installed(profile, tmp_path, compiler):
    return make_install(profile, tmp_path)


def invoke(installed, *, confirm=lambda scope: True, expected=None):
    root, _, guardian, _, receipt = installed
    return run.run_native(root, guardian, "sample", expected or receipt, confirm=confirm)


@pytest.fixture
def runner(installed, monkeypatch):
    """Inspect staging and fixed argv; never execute the fixture outside isolation."""
    root = installed[0]
    calls = []
    def execute(command, parent, check, deadline, *, artifact=False):
        check()
        calls.append(command)
        assert not artifact
        assert "--unshare-all" in command and "--clearenv" in command
        assert "--bind" not in command and "--fsize=1048576" in command
        assert command[-1] == "/workspace/program"
        stage = Path(command[command.index("/workspace") - 1])
        assert stage.parent == parent and not stage.is_relative_to(root.parents[1])
        assert {p.name for p in stage.iterdir()} == {"program"}
        assert (stage / "program").stat().st_mode & 0o7777 == 0o700
        original = root / "developer-installed/sample/program"
        assert (stage / "program").read_bytes() == original.read_bytes()
        assert not original.stat().st_mode & 0o111
        return {"exit_code": 0, "log": "fixture result\n"}
    monkeypatch.setattr(run, "_execute_command", execute)
    return calls


def test_run_exact_bytes_with_fresh_confirmation(installed, runner):
    root, _, guardian, head, receipt = installed
    scopes = []
    result = invoke(installed, confirm=lambda scope: scopes.append(scope) or True)
    assert result["state"] == "completed" and result["exit_code"] == 0
    assert result["commit_sha"] == head and result["receipt_sha256"] == receipt
    original = root / "developer-installed/sample/program"
    assert scopes == [f"run-native:sample:{receipt}:{head}:{digest(original.read_bytes())}"]
    assert result["log_sha256"] == digest(b"fixture result\n")
    assert result["activation"] == "not-authorized"
    assert not original.stat().st_mode & 0o111
    assert not guardian.approvals
    assert not list(root.parents[3].glob(".developer-run-*"))
    # A prior successful run is not an authorization for another one.
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(installed, confirm=lambda scope: False)
    assert len(runner) == 1


def test_run_denied_before_staging(installed, runner):
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(installed, confirm=lambda scope: False)
    assert not runner
    assert not list(installed[0].parents[3].glob(".developer-run-*"))


def test_run_wrong_receipt_never_confirms(installed, runner):
    with pytest.raises(PermissionError, match="receipt digest mismatch"):
        invoke(installed, expected="0"*64, confirm=lambda scope: pytest.fail("wrong receipt"))
    assert not runner


@pytest.mark.parametrize("tamper", ["program", "receipt", "mode", "extra"])
def test_run_rejects_tampered_installation(installed, runner, tamper):
    target = installed[0] / "developer-installed/sample"
    if tamper == "mode":
        (target / "program").chmod(0o700)
    else:
        (target / ("receipt.json" if tamper == "receipt" else tamper)).write_bytes(b"changed")
    with pytest.raises((ValueError, PermissionError)):
        invoke(installed, confirm=lambda scope: pytest.fail("tampered installation"))
    assert not runner


def test_run_revocation_during_confirmation(installed, runner):
    def revoke(scope):
        installed[1].set_stopped(True)
        installed[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        invoke(installed, confirm=revoke)
    assert not runner


def test_run_rechecks_installation_after_confirmation(installed, runner):
    def change(scope):
        (installed[0] / "developer-installed/sample/program").write_bytes(b"changed")
        return True
    with pytest.raises((ValueError, PermissionError)):
        invoke(installed, confirm=change)
    assert not runner


def test_nonzero_exit_is_not_success(installed, runner, monkeypatch):
    real = run._execute_command
    def fail(*args, **kwargs):
        result = real(*args, **kwargs)
        return {**result, "exit_code": 7}
    monkeypatch.setattr(run, "_execute_command", fail)
    result = invoke(installed)
    assert result["state"] == "failed" and result["exit_code"] == 7
    assert not list(installed[0].parents[3].glob(".developer-run-*"))


def test_revocation_after_execution_does_not_report_success(installed, runner, monkeypatch):
    real = run._execute_command
    def revoke(*args, **kwargs):
        result = real(*args, **kwargs)
        installed[1].set_stopped(True)
        return result
    monkeypatch.setattr(run, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        invoke(installed)
    assert not list(installed[0].parents[3].glob(".developer-run-*"))


def test_retired_application_cannot_run(installed, runner):
    root, _, guardian, _, receipt = installed
    install.uninstall_native(root, guardian, "sample", receipt, confirm=lambda scope: True)
    with pytest.raises(FileNotFoundError):
        invoke(installed, confirm=lambda scope: pytest.fail("retired"))
    assert not runner


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit real native application execution gate required")
@pytest.mark.parametrize("code", [0, 7])
def test_real_native_application_execution(profile, tmp_path, code):
    source = (b'#include <stdio.h>\n#include <unistd.h>\n#include <fcntl.h>\n'
              b'int main(void) {\n'
              b' if (access("/home", F_OK) == 0) return 90;\n'
              b' int fd = open("/workspace/program", O_WRONLY);\n'
              b' if (fd >= 0) { close(fd); return 91; }\n'
              b' puts("NEXUS_NATIVE_FIXTURE_EXECUTED");\n'
              + f" return {code};\n}}\n".encode())
    installed = make_install(profile, tmp_path, {"main.c": source})
    result = invoke(installed)
    assert result["exit_code"] == code
    assert result["state"] == ("completed" if code == 0 else "failed")
    assert result["log"].strip() == "NEXUS_NATIVE_FIXTURE_EXECUTED"
    assert not (installed[0] / "developer-installed/sample/program").stat().st_mode & 0o111
    assert not list(installed[0].parents[3].glob(".developer-run-*"))
    print(f"NATIVE DEVELOPER APPLICATION RUN EXIT {code}: PASS", flush=True)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit real systemd cancellation gate required")
def test_real_running_application_is_stopped_on_revocation(profile, tmp_path, monkeypatch):
    installed = make_install(profile, tmp_path, {
        "main.c": b"#include <unistd.h>\nint main(void) { sleep(20); return 0; }\n"})
    real = sandbox._systemctl
    observed = []
    def revoke(*args):
        result = real(*args)
        if (args[0] == "show" and "ActiveState=active" in result.stdout
                and "SubState=running" in result.stdout and not observed):
            observed.append(args[1])
            installed[1].set_stopped(True)
        return result
    monkeypatch.setattr(sandbox, "_systemctl", revoke)
    with pytest.raises(PermissionError):
        invoke(installed)
    assert len(observed) == 1
    state = subprocess.run(["/usr/bin/systemctl", "--user", "is-active", observed[0]],
                           capture_output=True, timeout=10)
    assert state.returncode != 0
    assert not list(installed[0].parents[3].glob(".developer-run-*"))
    print("NATIVE DEVELOPER APPLICATION REVOCATION: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_specific_approval_policy_remains_required(installed, runner, monkeypatch, replacement, phase):
    guardian = installed[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(run.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == run.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(installed, confirm=confirm)
    assert not runner
