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
    def request(port, path, body):
        assert path == "/session/test/execute/async"
        assert "backend_health" in body["script"]
        return {"health": {"status": "ok", "database": "ok", "release_sha": SHA}}
    monkeypatch.setattr(probe, "request", request)
    assert probe.check_health(1234, "/session/test", SHA)["release_sha"] == SHA


@pytest.mark.parametrize("value", [
    {"failed": True},
    {"health": {"status": "ok", "database": "ok", "release_sha": "b" * 40}},
    {"health": {"status": "ok", "database": "failed", "release_sha": SHA}},
    {"health": {"status": "failed", "database": "ok", "release_sha": SHA}},
    None,
])
def test_ipc_refuses_invalid_evidence(monkeypatch, value):
    monkeypatch.setattr(probe, "request", lambda *args: value)
    with pytest.raises(RuntimeError):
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
    assert "/dev/stderr" not in command
    with pytest.raises(ValueError):
        lifecycle.desktop_probe_argv("invalid")
