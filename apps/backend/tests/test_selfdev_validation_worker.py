from pathlib import Path
import subprocess

import pytest

from nexus import selfdev_validation_worker as worker
from nexus.selfdev_validation_plan import CHECKS


@pytest.fixture
def case(tmp_path, monkeypatch):
    rootfs, workspace = tmp_path / "runtime", tmp_path / "candidate"
    rootfs.mkdir()
    workspace.mkdir(mode=0o700)
    for name in ("workspace", "tmp", "proc", "dev"):
        (rootfs / name).mkdir()
    class Guardian:
        def require(self, action):
            assert action == worker.ACTION
    monkeypatch.setattr(worker.os, "getuid", lambda: workspace.stat().st_uid or 1000)
    monkeypatch.setattr(worker.os, "geteuid", worker.os.getuid)
    if workspace.stat().st_uid == 0:
        # Tests run as root in some CI containers; use a real non-root fixture owner.
        import os
        os.chown(workspace, 1000, 1000)
    return dict(rootfs=rootfs, workspace=workspace, guardian=Guardian())


def test_fixed_command(case):
    for check in CHECKS:
        command = worker.build_command(check.name, rootfs=case["rootfs"], workspace=case["workspace"])
        assert command[-len(check.argv):] == list(check.argv)
        assert "--unshare-all" in command and "--disable-userns" in command
        assert "--clearenv" in command and "--share-net" not in command
        assert command[command.index("--ro-bind") + 2] == "/"
        assert command[command.index("--bind") + 2] == "/workspace"


def test_unknown_check(case):
    with pytest.raises(ValueError):
        worker.build_command("shell", rootfs=case["rootfs"], workspace=case["workspace"])


def test_overlap(case):
    with pytest.raises(ValueError):
        worker.build_command("python-tests", rootfs=case["workspace"], workspace=case["workspace"])


def test_unsafe_workspace(case):
    case["workspace"].chmod(0o755)
    with pytest.raises(PermissionError):
        worker.run_check("python-tests", **case)


def test_missing_sandbox(case, monkeypatch):
    monkeypatch.setattr(worker.os, "access", lambda *args: False)
    monkeypatch.setattr(worker.subprocess, "run", lambda *args, **kwargs: pytest.fail("Executed without sandbox"))
    assert worker.run_check("python-tests", **case) == "unavailable"


@pytest.mark.parametrize("code,expected", [(0, "passed"), (1, "failed"), (-9, "failed")])
def test_exit_codes(case, monkeypatch, code, expected):
    monkeypatch.setattr(worker.os, "access", lambda *args: True)
    def run(argv, **kwargs):
        assert argv[0] == worker.PRLIMIT and worker.BWRAP in argv
        assert kwargs["timeout"] == 300 and kwargs["cwd"] == "/"
        assert kwargs["env"] == {"PATH": "/usr/bin:/bin"}
        return subprocess.CompletedProcess(argv, code)
    monkeypatch.setattr(worker.subprocess, "run", run)
    assert worker.run_check("python-tests", **case) == expected


def test_timeout(case, monkeypatch):
    monkeypatch.setattr(worker.os, "access", lambda *args: True)
    def run(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 300)
    monkeypatch.setattr(worker.subprocess, "run", run)
    assert worker.run_check("python-tests", **case) == "timeout"


def test_guardian_denial(case, monkeypatch):
    def deny(action):
        raise PermissionError(action)
    case["guardian"].require = deny
    monkeypatch.setattr(worker.subprocess, "run", lambda *args, **kwargs: pytest.fail("Unauthorized execution"))
    with pytest.raises(PermissionError):
        worker.run_check("python-tests", **case)
