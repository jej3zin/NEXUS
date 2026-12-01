import asyncio
import os
from threading import Event

import pytest

from nexus import selfdev_startup_bridge as bridge


def test_unprovisioned(monkeypatch):
    def missing():
        raise FileNotFoundError()
    monkeypatch.setattr(bridge, '_endpoint', missing)
    assert asyncio.run(bridge.request_startup()) == 'unavailable'


def test_unsafe_endpoint(monkeypatch):
    def denied():
        raise PermissionError()
    monkeypatch.setattr(bridge, '_endpoint', denied)
    assert asyncio.run(bridge.request_startup()) == 'blocked'


@pytest.mark.parametrize('reply,expected', [(b'A','accepted'),(b'B','busy'),(b'D','blocked'),(b'X','unavailable')])
def test_real_socket_protocol(tmp_path, monkeypatch, reply, expected):
    path = tmp_path / 'startup.sock'
    monkeypatch.setattr(bridge, '_endpoint', lambda: (path, os.getuid()))
    async def run():
        async def handle(reader, writer):
            assert await reader.readexactly(1) == b'S'
            writer.write(reply)
            await writer.drain()
            writer.close()
            await writer.wait_closed()
        async with await asyncio.start_unix_server(handle, path) as server:
            assert await bridge.request_startup() == expected
    asyncio.run(run())


def test_wrong_peer_no_request(tmp_path, monkeypatch):
    path = tmp_path / 'startup.sock'
    monkeypatch.setattr(bridge, '_endpoint', lambda: (path, os.getuid()+1))
    async def run():
        received = asyncio.Event()
        async def handle(reader, writer):
            assert await reader.read() == b''
            writer.close()
            await writer.wait_closed()
            received.set()
        async with await asyncio.start_unix_server(handle, path):
            assert await bridge.request_startup() == 'blocked'
            await asyncio.wait_for(received.wait(), 2)
    asyncio.run(run())


def test_inbox_busy_and_authorization(tmp_path, monkeypatch):
    path = tmp_path / 'startup.sock'
    release = Event()
    seen = []
    uid = os.getuid() + 1
    monkeypatch.setattr(bridge, '_peer_uid', lambda sock: uid)
    monkeypatch.setattr(bridge, '_endpoint', lambda: (path, uid))
    def validate():
        seen.append('run')
        release.wait(3)
    def authorize():
        if release.is_set():
            raise PermissionError()
    async def run():
        inbox = bridge.StartupInbox(application_uid=uid, validate=validate, authorize=authorize)
        async with await asyncio.start_unix_server(inbox.handle, path):
            try:
                assert await bridge.request_startup() == 'accepted'
                assert await bridge.request_startup() == 'busy'
            finally:
                release.set()
                await asyncio.wait_for(inbox.active, 3)
            assert await bridge.request_startup() == 'blocked'
        assert seen == ['run']
    asyncio.run(run())


def test_inbox_rejects_other_uid(tmp_path, monkeypatch):
    path = tmp_path / 'startup.sock'
    uid = os.getuid()+1
    async def run():
        inbox = bridge.StartupInbox(application_uid=uid, validate=lambda: pytest.fail('Unauthorized'), authorize=lambda: None)
        async with await asyncio.start_unix_server(inbox.handle, path):
            reader, writer = await asyncio.open_unix_connection(path)
            assert await asyncio.wait_for(reader.read(), 2) == b''
            writer.close()
            await writer.wait_closed()
        assert inbox.active is None
    asyncio.run(run())


def test_unresponsive_peer_is_bounded(tmp_path, monkeypatch):
    path = tmp_path / 'startup.sock'
    monkeypatch.setattr(bridge, '_endpoint', lambda: (path, os.getuid()))
    async def run():
        completed = asyncio.Event()
        async def handle(reader, writer):
            await reader.read()
            writer.close()
            await writer.wait_closed()
            completed.set()
        async with await asyncio.start_unix_server(handle, path):
            assert await bridge.request_startup() == 'unavailable'
            await asyncio.wait_for(completed.wait(), 2)
    asyncio.run(run())
