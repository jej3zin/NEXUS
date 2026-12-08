"""Fixed Developer tasks with disposable managed profile; process adapter simulated."""
import hashlib
import os
from pathlib import Path
import subprocess

import pytest

from nexus import developer_sandbox as sandbox
from nexus.developer import DeveloperStore
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile

HEAD = "b" * 40


@pytest.fixture
def workspace(profile):
    root, manager, owner, _ = profile
    parent = root / "workspaces"
    parent.mkdir(mode=0o700)
    work = parent / "fixture"
    work.mkdir(mode=0o700)
    (work / ".git").mkdir(mode=0o700)
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({sandbox.ACTION})))
    return root, work, owner, guardian


def invoke(workspace, task="python-tests", expected=HEAD, confirm=lambda scope: True):
    root, work, owner, guardian = workspace
    return sandbox.run_task(root, guardian, work.name, task, expected, confirm=confirm)


def adapter(monkeypatch, *, log="Ran 1 test in 0.001s\nOK\n", code=0, effect=None):
    calls = []

    def execute(work, argv, check, deadline):
        check()
        calls.append(argv)
        if argv == sandbox.HEAD:
            return {"exit_code": 0, "log": HEAD + "\n"}
        if argv == sandbox.STATUS:
            return {"exit_code": 0, "log": ""}
        if effect is not None:
            effect()
        check()
        return {"exit_code": code, "log": log}

    monkeypatch.setattr(sandbox, "_execute", execute)
    return calls


def test_recorded_task_pins_sha_and_log(workspace, monkeypatch):
    calls = adapter(monkeypatch)
    scopes = []
    result = invoke(workspace, confirm=lambda scope: scopes.append(scope) or True)
    assert scopes == ["python-tests:fixture:" + HEAD]
    assert result["state"] == "passed"
    assert calls == [sandbox.STATUS, sandbox.HEAD, sandbox.TASKS["python-tests"], sandbox.STATUS, sandbox.HEAD]
    row = DeveloperStore(workspace[0] / "nexus.db").run_detail(result["run_id"])
    assert row["commit_sha"] == HEAD
    assert row["log_sha256"] == hashlib.sha256(row["log"].encode()).hexdigest()
    assert not workspace[3].approvals


def test_zero_tests_not_pass(workspace, monkeypatch):
    adapter(monkeypatch, log="Ran 0 tests in 0.000s\nOK\n")
    assert invoke(workspace)["state"] == "interrupted"


def test_nonzero_test_run_is_failed(workspace, monkeypatch):
    adapter(monkeypatch, code=1)
    assert invoke(workspace)["state"] == "failed"


def test_confirmation_rejected_before_any_execution(workspace, monkeypatch):
    calls = adapter(monkeypatch)
    with pytest.raises(PermissionError):
        invoke(workspace, confirm=lambda scope: False)
    assert not calls
    assert DeveloperStore(workspace[0] / "nexus.db").runs() == []


def test_wrong_commit_blocks_test_execution(workspace, monkeypatch):
    calls = adapter(monkeypatch)
    with pytest.raises(PermissionError, match="commit changed"):
        invoke(workspace, expected="c" * 40)
    assert calls == [sandbox.STATUS, sandbox.HEAD]


def test_stop_resume_interrupts_run(workspace, monkeypatch):
    owner = workspace[2]

    def effect():
        owner.set_stopped(True)
        owner.set_stopped(False)

    adapter(monkeypatch, effect=effect)
    with pytest.raises(PermissionError):
        invoke(workspace)
    row = DeveloperStore(workspace[0] / "nexus.db").runs()[0]
    assert row["state"] == "interrupted" and row["log_sha256"] is None


def test_read_only_task_has_no_test_record(workspace, monkeypatch):
    calls = adapter(monkeypatch, log="fixture\n")
    assert invoke(workspace, task="git-log")["log"] == "fixture\n"
    assert calls == [sandbox.HEAD, sandbox.TASKS["git-log"], sandbox.HEAD]
    assert DeveloperStore(workspace[0] / "nexus.db").runs() == []


def test_command_boundary(workspace):
    work = workspace[1]
    command = sandbox.sandbox_command(work, sandbox.TASKS["python-tests"])
    assert "--unshare-all" in command and "--clearenv" in command
    assert "--bind" not in command
    assert command[command.index(str(work)) - 1] == "--ro-bind"
    assert str(workspace[0] / "nexus.db") not in command
    with pytest.raises(PermissionError):
        sandbox.sandbox_command(work, ("/bin/sh", "-c", "true"))


def test_external_git_alternates_rejected(workspace):
    work = workspace[1]
    path = work / ".git/objects/info"
    path.mkdir(parents=True)
    (path / "alternates").write_text("/outside")
    with pytest.raises(PermissionError, match="External Git"):
        sandbox.sandbox_command(work, sandbox.HEAD)


def test_lock_prevents_second_operation(workspace):
    parent = workspace[1].parent
    with sandbox.workspace_lock(parent):
        with pytest.raises(BlockingIOError):
            with sandbox.workspace_lock(parent):
                pytest.fail("Concurrent operation admitted")


def test_invalid_task_never_confirms(workspace):
    with pytest.raises(ValueError):
        invoke(workspace, task="shell", confirm=lambda scope: pytest.fail("unknown task"))


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit isolated native sandbox test required")
def test_native_offline_read_only_workspace(workspace):
    root, work, owner, guardian = workspace
    # This synthetic repository contains no owner data or credentials.
    def git(*args):
        return subprocess.run(["/usr/bin/git", "-C", str(work),
            "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
            check=True, capture_output=True, text=True).stdout.strip()
    git("init", "--template=")
    (work / ".git").chmod(0o700)
    test_source = (
        "import pathlib, unittest\n"
        "class SandboxTests(unittest.TestCase):\n"
        "    def test_boundaries(self):\n"
        "        with self.assertRaises(OSError):\n"
        "            pathlib.Path('/workspace/forbidden').write_text('no')\n"
        "        self.assertFalse(pathlib.Path(" + repr(str(root / "nexus.db")) + ").exists())\n"
        "        self.assertFalse(pathlib.Path(" + repr(str(owner.path)) + ").exists())\n"
        "        routes = pathlib.Path('/proc/net/route').read_text().splitlines()[1:]\n"
        "        self.assertFalse(any(row.split()[1] == '00000000' for row in routes if row.split()))\n"
    )
    (work / "test_fixture.py").write_text(test_source)
    git("add", "test_fixture.py")
    git("commit", "-m", "Synthetic fixture")
    commit = git("rev-parse", "HEAD")
    result = invoke(workspace, expected=commit)
    assert result["state"] == "passed", result
    assert sandbox.positive_unittest_count(result["log"])
    assert not (work / "forbidden").exists()
    assert git("status", "--porcelain", "--untracked-files=all") == ""
    assert git("rev-parse", "HEAD") == commit
    print("NATIVE DEVELOPER OFFLINE READ-ONLY: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
def test_task_specific_policy_revoked_during_run(workspace, monkeypatch, replacement):
    guardian = workspace[3]
    def effect():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(sandbox.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    adapter(monkeypatch, effect=effect)
    with pytest.raises(PermissionError, match="task approval policy changed"):
        invoke(workspace)
    row = DeveloperStore(workspace[0] / "nexus.db").runs()[0]
    assert row["state"] == "interrupted" and row["log_sha256"] is None


@pytest.mark.parametrize("replacement", ["deny", "allow"])
def test_task_specific_policy_required_at_entry(workspace, monkeypatch, replacement):
    allowed = {"developer.execute"}
    if replacement == "allow":
        allowed.add(sandbox.ACTION)
    workspace[3].policy = Policy(allowed=frozenset(allowed))
    calls = adapter(monkeypatch)
    with pytest.raises(PermissionError, match="task approval policy changed"):
        invoke(workspace, confirm=lambda scope: pytest.fail("Unexpected confirmation"))
    assert not calls


@pytest.mark.parametrize("fault", ["late_poll", "late_cleanup", "duplicate", "missing", "revoked"])
def test_executor_rejects_invalid_completion_and_stops_unit(workspace, monkeypatch, fault):
    from types import SimpleNamespace
    now = [10.0]
    stopped = []
    revoked = [False]
    monkeypatch.setattr(sandbox.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(sandbox.subprocess, "run", lambda *args, **kwargs: None)
    def check():
        if revoked[0]:
            raise PermissionError("Revoked fixture")
    def systemctl(*args):
        if args[0] == "stop":
            stopped.append(args[1])
            if fault == "late_cleanup":
                now[0] = 21.0
            return
        assert args[0] == "show"
        value = "ActiveState=active\nSubState=exited\nResult=success\nExecMainStatus=0\n"
        if fault == "late_poll":
            now[0] = 21.0
        elif fault == "duplicate":
            value += "Result=success\n"
        elif fault == "missing":
            value = value.replace("SubState=exited\n", "")
        elif fault == "revoked":
            revoked[0] = True
        return SimpleNamespace(stdout=value)
    monkeypatch.setattr(sandbox, "_systemctl", systemctl)
    command = sandbox.sandbox_command(workspace[1], sandbox.HEAD)
    error = TimeoutError if fault.startswith("late") else PermissionError if fault == "revoked" else RuntimeError
    with pytest.raises(error):
        sandbox._execute_command(command, workspace[1].parent, check, 20.0)
    assert len(stopped) == 1
    assert stopped[0].startswith("nexus-developer-") and stopped[0].endswith(".service")
