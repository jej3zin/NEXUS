"""Test-only transport and native IPC evidence checks."""
import asyncio
import importlib.util
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("desktop_probe", HERE / "managed-desktop-probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
SHA = "a" * 40


def test_ipc_requires_exact_release(monkeypatch):
    calls = []
    def request(port, path, body, **kwargs):
        assert path == "/session/test/execute/sync"
        calls.append(body)
        if len(calls) == 1:
            assert "backend_health" in body["script"]
            return True
        assert body["args"] == calls[0]["args"]
        if len(calls) == 2:
            return {"pending": True}
        return {"health": {"status": "ok", "database": "ok", "release_sha": SHA}}
    monkeypatch.setattr(probe, "request", request)
    assert probe.check_health(1234, "/session/test", SHA)["release_sha"] == SHA
    assert len(calls) == 3


@pytest.mark.parametrize("value", [
    {"failed": True},
    {"health": {"status": "ok", "database": "ok", "release_sha": "b" * 40}},
    {"health": {"status": "ok", "database": "failed", "release_sha": SHA}},
    {"health": {"status": "failed", "database": "ok", "release_sha": SHA}},
    None,
])
def test_ipc_refuses_invalid_evidence(monkeypatch, value):
    replies = iter([True, value])
    monkeypatch.setattr(probe, "request", lambda *args, **kwargs: next(replies))
    with pytest.raises(RuntimeError):
        probe.check_health(1234, "/session/test", SHA)


def test_ipc_does_not_retry_failed_dispatch(monkeypatch):
    calls = []
    def request(*args, **kwargs):
        calls.append(args)
        raise RuntimeError("WebDriver HTTP 500: unknown error")
    monkeypatch.setattr(probe, "request", request)
    with pytest.raises(RuntimeError, match="HTTP 500"):
        probe.check_health(1234, "/session/test", SHA)
    assert len(calls) == 1


def test_ipc_rejects_unacknowledged_dispatch(monkeypatch):
    monkeypatch.setattr(probe, "request", lambda *args, **kwargs: False)
    with pytest.raises(RuntimeError, match="dispatch not acknowledged"):
        probe.check_health(1234, "/session/test", SHA)


def test_ipc_rejects_late_completion(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(probe.time, "monotonic", lambda: now[0])
    def request(port, path, body, **kwargs):
        if "backend_health" in body["script"]:
            return True
        now[0] = 13.0
        return {"health": {"status": "ok", "database": "ok", "release_sha": SHA}}
    monkeypatch.setattr(probe, "request", request)
    with pytest.raises(TimeoutError):
        probe.check_health(1234, "/session/test", SHA)


def test_bridge_forwards_only_to_fixture_socket(tmp_path, monkeypatch):
    path = tmp_path / "backend.sock"
    monkeypatch.setattr(probe, "SOCKET", str(path))

    async def exercise():
        async def echo(reader, writer):
            try:
                data = await reader.readexactly(4)
                writer.write(data.upper())
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        backend = await asyncio.start_unix_server(echo, path)
        bridge = await asyncio.start_server(probe.forward, "127.0.0.1", 0)
        async with backend, bridge:
            reader, writer = await asyncio.open_connection("127.0.0.1", bridge.sockets[0].getsockname()[1])
            try:
                writer.write(b"ping")
                await writer.drain()
                assert await asyncio.wait_for(reader.readexactly(4), 2) == b"PING"
                assert await asyncio.wait_for(reader.read(), 2) == b""
            finally:
                writer.close()
                await writer.wait_closed()
        await asyncio.sleep(0)

    asyncio.run(exercise())


def test_lifecycle_reuses_validated_xvfb_wrapper():
    spec = importlib.util.spec_from_file_location("native_lifecycle", HERE / "native-lifecycle-test.py")
    lifecycle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lifecycle)
    command = lifecycle.desktop_probe_argv(SHA)
    assert command[:3] == ["/bin/sh", "-c", lifecycle.load("validation-plan").XVFB_WRAPPER]
    assert 'xvfb-run -a -e "$log" "$@"' in command[2]
    assert command[-2:] == ["/desktop-probe.py", SHA]
    assert command[4:7] == ["/usr/bin/dbus-run-session", "--config-file=/etc/nexus-session.conf", "--"]
    assert "/dev/stderr" not in command
    with pytest.raises(ValueError):
        lifecycle.desktop_probe_argv("invalid")


def test_desktop_guest_machine_identity_is_disposable(tmp_path):
    import re
    import os
    spec = importlib.util.spec_from_file_location("native_lifecycle", HERE / "native-lifecycle-test.py")
    lifecycle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lifecycle)
    sandbox = lifecycle.load("sandbox-check")
    first = lifecycle.desktop_guest_config(sandbox, tmp_path / "one") / "machine-id"
    second = lifecycle.desktop_guest_config(sandbox, tmp_path / "two") / "machine-id"
    assert re.fullmatch(r"[0-9a-f]{32}\n", first.read_text())
    assert first.read_text() != second.read_text()
    assert first.stat().st_mode & 0o777 == 0o600
    assert not first.is_symlink()


def test_webdriver_http_error_has_bounded_identifier(monkeypatch):
    from io import BytesIO
    from urllib.error import HTTPError

    class Opener:
        def open(self, req, timeout):
            raise HTTPError(req.full_url, 500, "Internal Server Error", {},
                            BytesIO(b'{"value":{"error":"unknown error","message":"private detail"}}'))

    monkeypatch.setattr(probe, "build_opener", lambda *args: Opener())
    with pytest.raises(RuntimeError, match="^WebDriver HTTP 500: unknown error$"):
        probe.request(1234, "/session/test/execute/async", {})


def test_fixture_review_admits_only_named_generated_state(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("native_lifecycle", HERE / "native-lifecycle-test.py")
    lifecycle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lifecycle)
    files = set(lifecycle.FIXTURE_STATE_FILES)
    monkeypatch.setattr(lifecycle, "inventory", lambda root: (files, set()))
    assert lifecycle.reviewed_fixture_paths(tmp_path) == tuple(sorted(files))
    files.add("nexus/foundation/unreviewed.json")
    with pytest.raises(ValueError, match="unreviewed.json"):
        lifecycle.reviewed_fixture_paths(tmp_path)
    files.clear()
    with pytest.raises(ValueError, match="Unexpected synthetic fixture inventory"):
        lifecycle.reviewed_fixture_paths(tmp_path)


def test_desktop_bus_disables_service_discovery(tmp_path):
    import xml.etree.ElementTree as ET
    spec = importlib.util.spec_from_file_location("native_lifecycle", HERE / "native-lifecycle-test.py")
    lifecycle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lifecycle)
    config = lifecycle.desktop_guest_config(lifecycle.load("sandbox-check"), tmp_path / "etc")
    path = config / "nexus-session.conf"
    assert path.stat().st_mode & 0o777 == 0o600
    doc = ET.parse(path).getroot()
    assert doc.tag == "busconfig"
    assert [node.tag for node in doc] == ["type", "listen", "auth", "policy"]
    assert doc.findtext("type") == "session"
    assert doc.findtext("listen") == "unix:tmpdir=/tmp"
    assert doc.findtext("auth") == "EXTERNAL"
    # No includes, service directories, systemd activation or host addresses.
    assert not any(node.tag in {"include", "includedir", "servicedir",
                                "standard_session_servicedirs", "systemd_activation"}
                   for node in doc.iter())


def test_webdriver_crash_diagnostic_classifies_without_raw_message(monkeypatch):
    from io import BytesIO
    from urllib.error import HTTPError
    class Opener:
        def open(self, req, timeout):
            raise HTTPError(req.full_url, 500, "Internal Server Error", {},
                            BytesIO(b'{"value":{"error":"unknown error","message":"Web process crashed; private detail"}}'))
    monkeypatch.setattr(probe, "build_opener", lambda *args: Opener())
    with pytest.raises(RuntimeError, match=r"^WebDriver HTTP 500: unknown error \(process_crash\)$"):
        probe.request(1234, "/session/test/execute/sync", {})


def test_desktop_unit_preserves_resource_limits(tmp_path):
    spec = importlib.util.spec_from_file_location("native_lifecycle", HERE / "native-lifecycle-test.py")
    lifecycle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lifecycle)
    log = tmp_path / "desktop-service.log"
    properties = lifecycle.desktop_unit_properties(log)
    assert set(properties) == {
        "--property=Type=exec", "--property=KillMode=control-group",
        "--property=StandardOutput=append:" + str(log),
        "--property=StandardError=append:" + str(log),
        "--property=LimitFSIZE=1G",
        "--property=RuntimeMaxSec=180", "--property=TimeoutStopSec=5s",
        "--property=MemoryMax=4G", "--property=CPUQuota=200%",
        "--property=TasksMax=128", "--property=NoNewPrivileges=yes",
        "--property=LimitCORE=0", "--property=UMask=0077",
    }
    assert len(properties) == len(set(properties))
