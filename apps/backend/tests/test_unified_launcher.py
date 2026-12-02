"""Unified launcher regression tests using the actual Foundation backend."""
import importlib.util
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/launch-foundation.py"
spec = importlib.util.spec_from_file_location("foundation_launcher", SCRIPT)
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux process groups")


def test_occupied_port_is_not_taken_over():
    with launcher.reserve_port(0) as existing:
        with pytest.raises(OSError):
            launcher.reserve_port(existing.getsockname()[1])
        assert existing.fileno() >= 0


def test_group_shutdown():
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                               start_new_session=True)
    try:
        launcher.stop_group(process, timeout=2)
        assert process.poll() is not None
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def test_actual_backend_lifecycle(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    token = tmp_path / "nexus/foundation/api-token"
    result = launcher.supervise(
        [sys.executable, "-m", "uvicorn", "nexus.main:app"],
        [sys.executable, "-c", "import sys; sys.exit(0)"],
        token_path=token, stop=threading.Event(), port=0, ready_timeout=20,
    )
    assert result == 0
    assert token.exists()


def test_backend_failure_prevents_desktop_start(tmp_path):
    marker = tmp_path / "unexpected-desktop"
    with pytest.raises(RuntimeError, match="antes de ficar pronto"):
        launcher.supervise(
            [sys.executable, "-c", "raise SystemExit(2)"],
            [sys.executable, "-c", f"from pathlib import Path; Path({str(marker)!r}).touch()"],
            token_path=tmp_path / "token", stop=threading.Event(), port=0, ready_timeout=5,
        )
    assert not marker.exists()


def test_stop_before_launch(tmp_path):
    stop = threading.Event()
    stop.set()
    assert launcher.supervise(["missing-backend"], ["missing-desktop"], token_path=tmp_path / "token", stop=stop, port=0) == 0


def test_only_session_owner_removes_socket(tmp_path):
    path = tmp_path / "focus.sock"
    with launcher.own_session(tmp_path) as first:
        assert first
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as existing:
            existing.bind(str(path))
            existing.listen()
            with launcher.own_session(tmp_path) as second:
                assert not second
                assert launcher.request_focus(tmp_path)
                client, _ = existing.accept()
                client.close()
            assert path.exists()
    assert not path.exists()


def test_control_requires_private_reply_endpoint(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    binary = tmp_path / "nexus"
    target = tmp_path / "config/autostart/com.nexus.foundation.desktop"
    import json
    with launcher.session_control(tmp_path) as server, socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
        client.bind(str(tmp_path / "reply-test"))
        client.connect(str(tmp_path / "control.sock"))
        client.settimeout(1)
        for command, expected in [(b"autostart-on", "on"), (b"status", "on"), (b"autostart-off", "off")]:
            client.send(command)
            assert not launcher.session_command(server, tmp_path, binary, 0)
            response = json.loads(client.recv(512))
            assert response["ok"] and response["autostart"] == expected
            assert target.exists() == (expected == "on")
        client.send(b"restart")
        assert launcher.session_command(server, tmp_path, binary, 0)
        assert json.loads(client.recv(512))["ok"]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as other:
            other.sendto(b"restart", str(tmp_path / "control.sock"))
            assert not launcher.session_command(server, tmp_path, binary, 0)


def test_unowned_autostart_entry_is_preserved(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    from foundation_entries import update
    target = tmp_path / "existing.desktop"
    target.write_text("[Desktop Entry]\nName=Outra entrada\n")
    with pytest.raises(ValueError):
        update(target, None)
    assert target.read_text() == "[Desktop Entry]\nName=Outra entrada\n"


@pytest.mark.parametrize("kind", ["fifo", "symlink", "hardlink", "binary", "oversized"])
def test_autostart_reports_and_preserves_foreign_entries(tmp_path, monkeypatch, kind):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from foundation_entries import MARKER, autostart_path, autostart_state, update
    target = autostart_path()
    target.parent.mkdir()
    donor = tmp_path / "original"
    donor.write_text(MARKER)
    if kind == "fifo":
        os.mkfifo(target)
    elif kind == "symlink":
        target.symlink_to(donor)
    elif kind == "hardlink":
        os.link(donor, target)
    elif kind == "binary":
        target.write_bytes(b"\xff")
    else:
        target.write_text(MARKER + "\n" + "x" * 16384)
    identity = target.lstat()
    assert autostart_state() == "foreign"
    for content in (None, MARKER):
        with pytest.raises(ValueError):
            update(target, content)
        assert os.path.samestat(identity, target.lstat())
    assert donor.read_text() == MARKER


def test_diagnostics_available_before_install(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    monkeypatch.setattr(launcher, "BACKEND", tmp_path / "missing-backend")
    monkeypatch.setattr(launcher.shutil, "which", lambda _: None)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert launcher.lifecycle_diagnostics(tmp_path / "missing-desktop") == {
        "backend_python_executable": False, "desktop_executable": False,
        "graphical_display_present": False, "autostart": "off", "systemd_user_unit": None,
    }
    assert list(tmp_path.iterdir()) == []
