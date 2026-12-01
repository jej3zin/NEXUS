import pytest

from nexus import selfdev_validation_worker as worker
from nexus.selfdev_process import ProcessReport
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
        import os
        os.chown(workspace, 1000, 1000)
    monkeypatch.setattr(worker, "missing_dependencies", lambda *args, **kwargs: ())
    monkeypatch.setattr(worker, "require_worker_budget", lambda: None)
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
    monkeypatch.setattr(worker, "_supervise", lambda *args, **kwargs: pytest.fail("Executed without sandbox"))
    assert worker.run_check("python-tests", **case) == "unavailable"


@pytest.mark.parametrize("outcome", ["passed", "failed", "timeout", "cancelled", "unavailable"])
def test_report_and_compatibility(case, monkeypatch, outcome):
    monkeypatch.setattr(worker.os, "access", lambda *args: True)
    report = ProcessReport(outcome, output=b"untrusted log", truncated=True)
    def run(argv, **kwargs):
        assert argv[0] == worker.PRLIMIT and worker.BWRAP in argv
        assert kwargs["timeout"] == 300
        kwargs["authorize"]()
        assert not kwargs["cancelled"]()
        return report
    monkeypatch.setattr(worker, "_supervise", run)
    assert worker.run_check_report("python-tests", **case) == report
    assert worker.run_check("python-tests", **case) == outcome


def test_guardian_denial(case, monkeypatch):
    def deny(action):
        raise PermissionError(action)
    case["guardian"].require = deny
    monkeypatch.setattr(worker, "_supervise", lambda *args, **kwargs: pytest.fail("Unauthorized execution"))
    with pytest.raises(PermissionError):
        worker.run_check("python-tests", **case)


def test_missing_dependencies(case, monkeypatch):
    monkeypatch.setattr(worker.os, "access", lambda *args: True)
    monkeypatch.setattr(worker, "missing_dependencies", lambda *args, **kwargs: ("/workspace/apps/backend/uv.lock",))
    monkeypatch.setattr(worker, "_supervise", lambda *args, **kwargs: pytest.fail("Missing dependencies must not launch"))
    report = worker.run_check_report("python-tests", **case)
    assert report.outcome == "unavailable"
    assert b"uv.lock" in report.output


def test_missing_aggregate_budget(case, monkeypatch):
    monkeypatch.setattr(worker.os, "access", lambda *args: True)
    def deny():
        raise PermissionError("No dedicated cgroup")
    monkeypatch.setattr(worker, "require_worker_budget", deny)
    monkeypatch.setattr(worker, "_supervise", lambda *args, **kwargs: pytest.fail("Unbounded execution"))
    report = worker.run_check_report("python-tests", **case)
    assert report.outcome == "unavailable"
    assert b"resource limits" in report.output


def test_budget_rechecked_during_execution(case, monkeypatch):
    monkeypatch.setattr(worker.os, "access", lambda *args: True)
    calls = []
    def budget():
        calls.append(1)
        if len(calls) > 1:
            raise PermissionError("Limit changed")
    monkeypatch.setattr(worker, "require_worker_budget", budget)
    def run(argv, **kwargs):
        with pytest.raises(PermissionError):
            kwargs["authorize"]()
        return ProcessReport("cancelled")
    monkeypatch.setattr(worker, "_supervise", run)
    assert worker.run_check("python-tests", **case) == "cancelled"
