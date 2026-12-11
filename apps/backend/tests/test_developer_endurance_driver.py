"""Synthetic driver tests; no actual host services or GPU calls."""
from pathlib import Path

import pytest

from nexus.developer_endurance import EndurancePlan
from nexus.developer_endurance_systemd import ServiceSpec
from nexus import developer_endurance_driver as driver

RUN = "d"*32


def fixture_spec(tmp_path, mode="pilot"):
    managed = tmp_path/"managed"
    directory = managed/"endurance/runs"/RUN
    spec = ServiceSpec(EndurancePlan("a"*40, "b"*64, "c"*64, mode),
                       RUN, "nexus-endurance-supervisor-"+RUN+".service",
                       str(directory))
    return managed, spec


@pytest.mark.parametrize("mode, switch", [
    ("pilot", None), ("8h", "--pretest-8h"), ("72h", "--soak-72h"),
])
def test_fixed_workload_command(tmp_path, mode, switch):
    managed, spec = fixture_spec(tmp_path, mode)
    release = managed/"releases"/spec.plan.release_sha
    models = managed/"endurance/models"
    work = Path(spec.run_directory)/"work"
    config = Path(spec.run_directory)/"etc"
    argv = driver.workload_command(spec, release, models, work, config,
                                   ("/dev/nvidiactl", "/dev/nvidia0"))
    assert argv[:2] == ("/usr/bin/bwrap", "--unshare-all")
    assert "--clearenv" in argv and "--die-with-parent" in argv
    assert ("--managed-cuda" in argv)
    assert any(argv[i:i+3] == ("--ro-bind", "/opt/cuda/targets/x86_64-linux/lib",
                                "/opt/cuda/lib64") for i in range(len(argv)))
    assert "LD_LIBRARY_PATH" not in argv
    assert "/opt/cuda" not in argv and "/opt" not in argv
    assert any(argv[i:i+3] == ("--ro-bind", str(release), "/release")
               for i in range(len(argv)))
    assert any(argv[i:i+3] == ("--ro-bind", str(models), "/models")
               for i in range(len(argv)))
    assert any(argv[i:i+3] == ("--bind", str(work), "/work")
               for i in range(len(argv)))
    assert "/release/runtime/python/bin/python3.12" in argv
    assert "/release/scripts/consolidation/endurance_pilot.py" in argv
    assert spec.plan.release_sha in argv and spec.plan.release_digest in argv
    assert "--confirm" in argv
    assert ("--pretest-8h" in argv) == (switch == "--pretest-8h")
    assert ("--soak-72h" in argv) == (switch == "--soak-72h")
    assert "/run/user" not in argv and "/var/lib/ollama" not in argv


def test_reject_unrelated_device(tmp_path):
    managed, spec = fixture_spec(tmp_path)
    with pytest.raises(ValueError):
        driver.workload_command(spec, managed, managed, managed, managed, ("/dev/sda",))


def test_start_requires_verified_plan(tmp_path, monkeypatch):
    managed, spec = fixture_spec(tmp_path)
    d = driver.SystemdDriver(managed, spec, check_exclusive=lambda: None)
    monkeypatch.setattr(driver, "_run", lambda *a, **k: pytest.fail("unexpected host call"))
    with pytest.raises(PermissionError):
        d.start(spec.plan, RUN, lambda: None)
    with pytest.raises(PermissionError):
        d.start(spec.plan, "e"*32, lambda: None)
    assert not d.attempted
    d.stop(RUN)
    assert d.quiescent(RUN)


def test_driver_rejects_directory_outside_managed(tmp_path):
    managed, spec = fixture_spec(tmp_path)
    with pytest.raises(ValueError):
        driver.SystemdDriver(managed/"other", spec, check_exclusive=lambda: None)


def test_cleanup_requires_cgroup_v2_and_empty_group(tmp_path, monkeypatch):
    managed, spec = fixture_spec(tmp_path)
    d = driver.SystemdDriver(managed, spec, check_exclusive=lambda: None)
    d.attempted = d.stopped = True
    assert not d.quiescent(RUN)
    d.group = "/test/"+spec.unit
    root = tmp_path/"cgroup"
    root.mkdir()
    monkeypatch.setattr(driver, "CGROUP_ROOT", root)
    assert not d.quiescent(RUN)
    (root/"cgroup.controllers").touch()
    group = root/d.group.lstrip("/")
    group.mkdir(parents=True)
    events = group/"cgroup.events"
    events.write_text("populated 1\nfrozen 0\n")
    assert not d.quiescent(RUN)
    events.write_text("populated 0\nfrozen 0\n")
    assert d.quiescent(RUN)
    events.write_text("populated 0\npopulated 1\n")
    assert not d.quiescent(RUN)
    events.unlink()
    assert not d.quiescent(RUN)
    group.rmdir()
    assert d.quiescent(RUN)


def test_no_completion_before_success(tmp_path):
    managed, spec = fixture_spec(tmp_path)
    d = driver.SystemdDriver(managed, spec, check_exclusive=lambda: None)
    with pytest.raises(PermissionError):
        d.completion(RUN)


def test_poll_preserves_observed_group_on_terminal_failure(tmp_path, monkeypatch):
    from types import SimpleNamespace

    managed, spec = fixture_spec(tmp_path)
    d = driver.SystemdDriver(managed, spec, check_exclusive=lambda: None)
    group = "/user.slice/test.slice/" + spec.unit
    fields = dict(Id=spec.unit, LoadState="loaded", ActiveState="active",
                  SubState="running", Result="success", ExecMainCode="0",
                  ExecMainStatus="0", InvocationID="e"*32, ControlGroup=group)
    monkeypatch.setattr(driver, "_supervisor", lambda spec: None)
    monkeypatch.setattr(driver, "_run", lambda *a, **kw: SimpleNamespace(
        stdout="\n".join(f"{k}={v}" for k, v in fields.items())))
    assert d.poll(RUN) == "running"
    fields.update(ActiveState="failed", SubState="failed", Result="exit-code",
                  ExecMainCode="1", ExecMainStatus="1", ControlGroup="")
    assert d.poll(RUN) == "failed"
    assert d.group == group
    assert not d.succeeded
    with pytest.raises(PermissionError):
        d.completion(RUN)


@pytest.fixture
def inhibitor_pipe(monkeypatch):
    # Exercise real pipes/process lifetime without taking any host power lock.
    original = driver.subprocess.Popen
    children, commands = [], []
    def spawn(command, **kwargs):
        commands.append(command)
        child = original(("/usr/bin/cat",), **kwargs)
        children.append(child)
        return child
    monkeypatch.setattr(driver.subprocess, "Popen", spawn)
    return children, commands


@pytest.mark.parametrize("outcome", ["success", "exception", "lost"])
def test_sleep_inhibitor_lifetime(inhibitor_pipe, outcome):
    children, commands = inhibitor_pipe
    def exercise():
        with driver.hold_sleep(RUN) as check:
            assert len(children) == 1
            check()
            assert commands == [("/usr/bin/systemd-inhibit",
                "--what=sleep:handle-lid-switch", "--mode=block",
                "--who=NEXUS-G6-"+RUN,
                "--why=Authorized isolated G6 endurance; temporary",
                "/usr/bin/cat")]
            if outcome == "exception":
                raise RuntimeError("cancelled")
            if outcome == "lost":
                children[0].kill()
                children[0].wait(timeout=3)
                check()
    if outcome == "success":
        exercise()
    else:
        with pytest.raises(RuntimeError if outcome == "exception" else PermissionError):
            exercise()
    assert children[0].poll() is not None
    assert children[0].stdin.closed and children[0].stdout.closed


def test_sleep_inhibitor_timeout_reaps_child(inhibitor_pipe, monkeypatch):
    children, _ = inhibitor_pipe
    monkeypatch.setattr(driver.select, "select", lambda *args: ([], [], []))
    with pytest.raises(PermissionError, match="timed out"):
        with driver.hold_sleep(RUN):
            pytest.fail("Inhibitor not acknowledged")
    assert children[0].poll() is not None
    assert children[0].stdin.closed and children[0].stdout.closed


def test_invalid_sleep_inhibitor_identity_never_spawns(inhibitor_pipe):
    children, _ = inhibitor_pipe
    with pytest.raises(ValueError):
        with driver.hold_sleep("invalid"):
            pytest.fail("Unexpected inhibitor")
    assert not children
