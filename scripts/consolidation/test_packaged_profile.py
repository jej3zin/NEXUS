"""Packaged launcher contract; no actual backend, desktop or socket starts."""
from contextlib import nullcontext
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


spec = importlib.util.spec_from_file_location(
    "start_profile", Path(__file__).resolve().parents[1]/"start-profile.py")
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


@pytest.fixture
def packaged(tmp_path, monkeypatch):
    release = tmp_path/"release"
    python = release/"runtime/python/bin/python3.12"
    desktop = release/"apps/desktop/src-tauri/target/release/nexus-desktop"
    for path in (python, desktop):
        path.parent.mkdir(parents=True, mode=0o700)
        path.touch(mode=0o700)
    monkeypatch.setattr(launcher, "REPO", release)
    monkeypatch.setattr(launcher.sys, "executable", str(python))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path/"isolated"))
    monkeypatch.setenv("NEXUS_MANAGED_RELEASE", "a"*40)
    monkeypatch.setenv("NEXUS_GUARDIAN_ROOT", "/not-adopted")
    monkeypatch.setenv("CARGO_TARGET_DIR", "/not-used")
    return release, python, desktop


@pytest.mark.parametrize("mode", ["private", "balanced", "development"])
def test_packaged_offline_only(packaged, mode):
    with pytest.raises(ValueError, match="offline"):
        launcher.start("endurance", mode, packaged=True)


def test_packaged_refuses_host_interpreter(packaged, monkeypatch):
    monkeypatch.setattr(launcher.sys, "executable", "/usr/bin/env")
    with pytest.raises(ValueError, match="packaged interpreter"):
        launcher.start("endurance", "offline", packaged=True)


def test_packaged_missing_desktop_is_rejected(packaged):
    _, _, desktop = packaged
    desktop.unlink()
    with pytest.raises(ValueError, match="compile"):
        launcher.start("endurance", "offline", packaged=True)


def test_packaged_fixed_paths_and_disposable_profile(packaged, monkeypatch, tmp_path):
    release, python, desktop = packaged
    backend = release/"apps/backend"
    backend.mkdir()
    listener = SimpleNamespace(setsockopt=lambda *a: None,
                               bind=lambda address: None, listen=lambda: None,
                               fileno=lambda: 17, close=lambda: None)
    monkeypatch.setattr(launcher.socket, "socket", lambda: nullcontext(listener))
    calls = []
    stopped = []

    def spawn(argv, **kwargs):
        calls.append((argv, kwargs))
        if len(calls) == 1:
            data = Path(kwargs["env"]["XDG_DATA_HOME"])/"nexus/foundation"
            data.mkdir(parents=True)
            (data/"api-token").write_text("fixture-token")
            return SimpleNamespace(poll=lambda: None, terminate=lambda: stopped.append("backend"),
                                   wait=lambda timeout: 0)
        return SimpleNamespace(poll=lambda: 0, returncode=0)

    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    monkeypatch.setattr(launcher, "build_opener", lambda *args: SimpleNamespace(
        open=lambda *a, **kw: nullcontext(SimpleNamespace(status=200))))
    assert launcher.start("endurance", "offline", packaged=True) == 0
    assert len(calls) == 2
    argv, options = calls[0]
    assert argv == [python, "-I", "-B", "-m", "uvicorn", "nexus.main:app", "--app-dir",
                    str(backend), "--fd", "17", "--log-level", "info"]
    assert options["cwd"] == backend and options["pass_fds"] == (17,)
    assert calls[1][0] == [desktop]
    for _, kwargs in calls:
        env = kwargs["env"]
        assert env["NEXUS_SESSION_MODE"] == "offline"
        assert env["NEXUS_GITHUB_AUTH"] == "0"
        assert "NEXUS_MANAGED_RELEASE" not in env
        assert "NEXUS_GUARDIAN_ROOT" not in env
        assert env["NEXUS_PROFILE_DESKTOP"] == str(desktop)
        for key in ("DATA", "CONFIG", "STATE", "CACHE"):
            assert Path(env[f"XDG_{key}_HOME"]) == tmp_path/"isolated/nexus-profiles/endurance"/key.lower()
    assert stopped == ["backend"]
