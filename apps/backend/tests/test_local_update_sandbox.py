"""Preflight is a diagnostic, never authorization or execution of candidate code."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts" / "local-ci"


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("missing", [[], ["uv", "cargo", "tauri-driver"]])
def test_toolchain_checked_inside_same_isolation(monkeypatch, missing):
    probe = load("sandbox-check")
    monkeypatch.setattr(probe.os, "getuid", lambda: 1000)
    monkeypatch.setattr(probe.shutil, "which", lambda _: "/usr/bin/bwrap")
    commands = []

    def run(command):
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout=json.dumps(missing), stderr="")

    monkeypatch.setattr(probe, "run_probe", run)
    result = probe.probe(toolchain=True)
    assert result["ready"] == (not missing)
    assert result["missing"] == missing
    assert result["dependency_cache_verified"] is False
    assert len(commands) == 2
    for command in commands:
        assert command[:len(probe.sandbox_prefix("/usr/bin/bwrap"))] == probe.sandbox_prefix("/usr/bin/bwrap")
        assert "--unshare-all" in command and "--clearenv" in command
        assert "--bind" not in command
    assert str(Path.home()) == commands[0][-1]


def test_probe_fails_closed_on_invalid_report(monkeypatch):
    probe = load("sandbox-check")
    monkeypatch.setattr(probe.os, "getuid", lambda: 1000)
    monkeypatch.setattr(probe.shutil, "which", lambda _: "/usr/bin/bwrap")
    monkeypatch.setattr(probe, "run_probe", lambda _: SimpleNamespace(
        returncode=0, stdout='["invented"]', stderr=""))
    assert probe.probe(toolchain=True) == {"ready": False, "reason": "toolchain_probe_failed"}


def test_private_report_dir_rejects_symlink_and_public_mode(tmp_path):
    validator = load("validate-candidate")
    private = validator.private_report_dir(tmp_path / "reports")
    assert private.stat().st_mode & 0o077 == 0
    link = tmp_path / "link"
    link.symlink_to(private, target_is_directory=True)
    with pytest.raises(PermissionError):
        validator.private_report_dir(link)
    private.chmod(0o755)
    with pytest.raises(PermissionError):
        validator.private_report_dir(private)


def test_missing_tools_block_before_archive(monkeypatch, tmp_path):
    validator = load("validate-candidate")
    unit = "nexus-validation-" + "a" * 32 + ".service"
    original = Path.read_text

    def read(path, *args, **kwargs):
        if str(path) == "/proc/self/cgroup":
            return "0::/user.slice/" + unit
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    monkeypatch.setattr(validator.planner, "plan", lambda *args: {"checks": []})
    monkeypatch.setattr(validator.os, "getuid", lambda: tmp_path.stat().st_uid or 1000)
    monkeypatch.setattr(validator.shutil, "which", lambda _: "/usr/bin/bwrap")
    reports = tmp_path / "reports"
    reports.mkdir(mode=0o700)
    monkeypatch.setattr(validator, "private_report_dir", lambda path: path)
    monkeypatch.setattr(validator.sandbox, "probe", lambda **kwargs: {
        "ready": False, "reason": "system_tools_missing", "missing": ["uv"]})
    monkeypatch.setattr(validator.subprocess, "run", lambda *args, **kwargs: pytest.fail("No candidate execution"))
    result = validator.validate(tmp_path, "a"*40, "b"*40, unit, reports)
    assert result["state"] == "blocked"
    assert result["results"] == []
    assert result["integration_allowed"] is False
    assert result["preflight"]["missing"] == ["uv"]
    assert not list(reports.iterdir())


def test_native_smoke_uses_locked_backend_python_and_offline_selenium():
    planner = load("validation-plan")
    smoke = [check for check in planner.CHECKS if check[0] == "native_smoke"]
    assert smoke == [("native_smoke", "apps/desktop", (
        "uv", "run", "--project", "../backend", "--locked", "--offline",
        "--with", "selenium>=4.30,<5", "xvfb-run", "-a", "python",
        "smoke_native.py", "src-tauri/target/release/nexus-desktop"))]


def test_only_disposable_home_is_mounted(tmp_path):
    probe = load("sandbox-check")
    run_home = tmp_path / "private-run-home"
    run_home.mkdir(mode=0o700)
    command = probe.sandbox_prefix("/usr/bin/bwrap", run_home=run_home)
    mounts = [command[i+1:i+3] for i, arg in enumerate(command) if arg == "--bind"]
    assert mounts == [[str(run_home), "/home"]]
    assert "--clearenv" in command and "--unshare-all" in command
    assert str(Path.home()) not in command
