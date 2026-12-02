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
