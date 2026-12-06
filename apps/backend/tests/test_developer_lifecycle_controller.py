"""Private lifecycle CLI: exact dispatch, no shell, native end-to-end."""
import json
import os
import sys

import pytest

from nexus import developer_lifecycle_controller as cli
from nexus import developer_build, developer_native_build, developer_arch_package
from nexus import developer_install, developer_run
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_native_build import make_project

HEAD = "a"*40
SHA = "b"*64
CASES = [
    ("build-python", developer_build, "build_python", ["workspace", HEAD, "source", SHA, "build"]),
    ("build-native", developer_native_build, "build_native", ["workspace", HEAD, "source", SHA, "build"]),
    ("package-arch", developer_arch_package, "create_package", ["build", SHA, "target"]),
    ("install-private", developer_install, "install_native", ["build", SHA, "target"]),
    ("run-private", developer_run, "run_native", ["target", SHA]),
    ("retire-private", developer_install, "uninstall_native", ["target", SHA]),
]


@pytest.mark.parametrize("operation,module,method,argv", CASES)
def test_exact_scoped_dispatch(monkeypatch, capsys, operation, module, method, argv):
    root, guardian = object(), object()
    calls = []
    def opening(actions):
        assert actions == {cli.ACTIONS[operation]}
        calls.append("open")
        return root, guardian
    monkeypatch.setattr(cli, "open_managed_controller", opening)
    result = {"state": "completed", "exit_code": 0, "activation": "not-authorized"}
    def run(*args, **kwargs):
        assert args == (root, guardian, *argv)
        assert kwargs == {"confirm": cli.confirm}
        calls.append("run")
        return result
    monkeypatch.setattr(module, method, run)
    assert cli.main([operation, *argv]) == 0
    assert calls == ["open", "run"]
    assert json.loads(capsys.readouterr().out) == result


@pytest.mark.parametrize("argv", [
    ["system-install"], ["system-remove"], ["system-rollback"], ["shell"],
    ["run-private", "target", SHA, "--force"],
    ["run-private", "/usr/bin/bash", SHA],
    ["run-private", "target", "wrong"],
    ["build-native", "workspace", "wrong", "source", SHA, "build"],
    ["install-private", "build", SHA, "../target"],
])
def test_invalid_arguments_never_open_state(monkeypatch, argv):
    monkeypatch.setattr(cli, "open_managed_controller",
                        lambda *a: pytest.fail("unapproved command opened state"))
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2


def test_failed_program_returns_nonzero(monkeypatch, capsys):
    monkeypatch.setattr(cli, "open_managed_controller", lambda *a: (None, None))
    monkeypatch.setattr(developer_run, "run_native", lambda *a, **kw: {
        "state": "failed", "exit_code": 7, "activation": "not-authorized"})
    assert cli.main(["run-private", "target", SHA]) == 1
    assert json.loads(capsys.readouterr().out)["exit_code"] == 7


@pytest.mark.parametrize("result", [
    {"state": "completed", "exit_code": 7, "activation": "not-authorized"},
    {"state": "completed", "exit_code": 0, "activation": "authorized"},
    {"state": "completed", "exit_code": True, "activation": "not-authorized"},
    {"authorization_to_execute": True},
])
def test_invalid_result_never_reports_success(monkeypatch, capsys, result):
    monkeypatch.setattr(cli, "open_managed_controller", lambda *a: (None, None))
    monkeypatch.setattr(developer_run, "run_native", lambda *a, **kw: result)
    assert cli.main(["run-private", "target", SHA]) == 1
    out = capsys.readouterr()
    assert not out.out
    assert json.loads(out.err)["state"] == "operation-unconfirmed"


@pytest.mark.parametrize("uid,tty", [(0, True), (1000, False)])
def test_confirmation_rejects_root_or_noninteractive(monkeypatch, uid, tty):
    monkeypatch.setattr(os, "getuid", lambda: uid)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: tty)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: tty)
    with pytest.raises(PermissionError):
        cli.confirm("fixture")


def test_confirmation_requires_exact_yes(monkeypatch):
    monkeypatch.setattr(os, "getuid", lambda: 1000)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert cli.confirm("fixture") is False
    monkeypatch.setattr("builtins.input", lambda prompt: "YES")
    assert cli.confirm("fixture") is True


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native lifecycle CLI gate")
def test_native_private_lifecycle_cli(profile, tmp_path, monkeypatch, capsys):
    root, owner, _, head, receipt = make_project(profile, tmp_path)
    guardians = []
    scopes = []
    def opening(actions):
        guardian = open_guardian(owner.path.parent, Policy(
            allowed=frozenset({"developer.execute"}), approval_required=frozenset(actions)))
        guardians.append(guardian)
        return root, guardian
    monkeypatch.setattr(cli, "open_managed_controller", opening)
    monkeypatch.setattr(cli, "confirm", lambda s: scopes.append(s) or True)
    def call(*argv):
        assert cli.main(list(argv)) == 0
        return json.loads(capsys.readouterr().out)
    build = call("build-native", "fixture", head, "original", receipt, "native")
    package = call("package-arch", "native", build["manifest_sha256"], "arch")
    assert package["signature"] == "unsigned" and package["installed"] is False
    installed = call("install-private", "native", build["manifest_sha256"], "sample")
    assert installed["state"] == "installed-inactive"
    assert not (root / "developer-installed/sample/program").stat().st_mode & 0o111
    ran = call("run-private", "sample", installed["receipt_sha256"])
    assert ran["state"] == "completed" and ran["activation"] == "not-authorized"
    retired = call("retire-private", "sample", installed["receipt_sha256"])
    assert retired["state"] == "retired"
    assert not (root / "developer-installed/sample").exists()
    assert developer_install.verify_installed(root / "developer-retired" / retired["retirement"],
                                              installed["receipt_sha256"])["commit_sha"] == head
    assert len(scopes) == 5 and all(not g.approvals for g in guardians)
    print("NATIVE DEVELOPER PRIVATE LIFECYCLE CLI: PASS", flush=True)
