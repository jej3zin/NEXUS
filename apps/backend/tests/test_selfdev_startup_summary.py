import asyncio
import os
import struct
from uuid import uuid4

import pytest

from nexus import selfdev_startup_bridge as bridge
from nexus.selfdev_startup_summary import MAX_BYTES, project_reports, encode_reports, decode_reports


def report():
    return dict(session=str(uuid4()), revision='a'*40, state='incomplete',
                started='2026-11-30T12:00:00+00:00', ended='2026-11-30T12:00:01+00:00',
                checks={'integrity': 'unavailable'}, output='secret', path='/private')


def test_only_summary_fields():
    result = decode_reports(encode_reports([report()]))[0]
    assert set(result) == {'session','revision','state','started','ended','checks'}
    assert 'secret' not in str(result)


@pytest.mark.parametrize('changes', [{'state':'passed'}, {'state':'running'},
                                    {'revision':'x'}, {'ended':'2026-11-29T12:00:00+00:00'},
                                    {'checks':{'arbitrary':'passed'}}])
def test_invalid_report(changes):
    with pytest.raises(ValueError):
        project_reports([dict(report(), **changes)])


def test_duplicate_report():
    row = report()
    with pytest.raises(ValueError):
        project_reports([row,row])


def test_real_summary_protocol(tmp_path, monkeypatch):
    path = tmp_path/'startup.sock'
    uid = os.getuid()+1
    monkeypatch.setattr(bridge, '_peer_uid', lambda sock: uid)
    monkeypatch.setattr(bridge, '_endpoint', lambda: (path, uid))
    row = report()
    async def run():
        inbox = bridge.StartupInbox(application_uid=uid, validate=lambda: pytest.fail('Not a validation request'),
                                    authorize=lambda: None, reports=lambda: [row])
        async with await asyncio.start_unix_server(inbox.handle, path):
            assert await bridge.request_reports() == project_reports([row])
        assert inbox.active is None
    asyncio.run(run())


def test_oversize_reply(tmp_path, monkeypatch):
    path = tmp_path/'startup.sock'
    monkeypatch.setattr(bridge, '_endpoint', lambda: (path, os.getuid()))
    async def run():
        async def handle(reader, writer):
            assert await reader.readexactly(1) == b'R'
            writer.write(struct.pack('!I', MAX_BYTES+1))
            await writer.drain()
            writer.close()
            await writer.wait_closed()
        async with await asyncio.start_unix_server(handle, path):
            assert await bridge.request_reports() is None
    asyncio.run(run())


def test_denied_summary(tmp_path, monkeypatch):
    path = tmp_path/'startup.sock'
    uid = os.getuid()+1
    monkeypatch.setattr(bridge, '_peer_uid', lambda sock: uid)
    monkeypatch.setattr(bridge, '_endpoint', lambda: (path, uid))
    def deny():
        raise PermissionError()
    async def run():
        inbox = bridge.StartupInbox(application_uid=uid, validate=lambda: None,
                                    authorize=lambda: None, reports=deny)
        async with await asyncio.start_unix_server(inbox.handle, path):
            assert await bridge.request_reports() is None
    asyncio.run(run())
