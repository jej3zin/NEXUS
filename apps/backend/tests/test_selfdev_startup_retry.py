import asyncio
import os
import sqlite3

import pytest

from nexus import selfdev_availability as availability
from nexus import selfdev_startup_bridge as bridge


@pytest.fixture
def database(tmp_path):
    path = tmp_path/'nexus.db'
    with sqlite3.connect(path) as db:
        db.executescript("""CREATE TABLE guardian_state(id INTEGER PRIMARY KEY, stopped INTEGER);
            INSERT INTO guardian_state VALUES(1,0);
            CREATE TABLE guardian_audit(id INTEGER PRIMARY KEY, action TEXT, decision TEXT);
            CREATE TABLE agent_availability(kind TEXT,name TEXT,enabled INTEGER);
            CREATE TABLE agent_availability_epoch(agent TEXT, revision INTEGER);""")
    return path


def simulate(monkeypatch, database, *, replies, heartbeats, disable_at=(), enable_at=()):
    now = [0.0]
    sent, requests, statuses = [], [], []
    monkeypatch.setattr(availability, 'monotonic', lambda: now[0])

    async def send(token):
        sent.append(token)
        return heartbeats[len(sent)-1] if len(sent)<=len(heartbeats) else True

    async def request():
        assert sent[-1] != availability.DISABLED
        requests.append(now[0])
        return replies[len(requests)-1]

    async def sleep(seconds):
        index = len(sent)
        if index in disable_at:
            with sqlite3.connect(database) as db:
                db.execute("INSERT INTO agent_availability VALUES ('agent','developer',0)")
        if index in enable_at:
            with sqlite3.connect(database) as db:
                db.execute('UPDATE agent_availability SET enabled=1')
                db.execute("INSERT INTO agent_availability_epoch VALUES ('developer',1)")
        if index >= len(heartbeats):
            raise asyncio.CancelledError()
        now[0] += seconds

    monkeypatch.setattr(bridge,'send_availability',send)
    monkeypatch.setattr(bridge,'request_startup',request)
    monkeypatch.setattr(availability.asyncio,'sleep',sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(availability.watch_availability(database,statuses.append))
    assert sent[-1] == availability.DISABLED
    return requests, statuses


def test_busy_and_pre_send_failure_backoff_then_accept(monkeypatch,database):
    requests,statuses=simulate(monkeypatch,database,replies=['busy','unavailable','accepted'],heartbeats=[True]*8)
    assert requests==[0,2,6]
    assert statuses==['busy','unavailable','unavailable','accepted','accepted','accepted','accepted','accepted']


def test_missing_heartbeat_does_not_spend_attempt(monkeypatch,database):
    requests,statuses=simulate(monkeypatch,database,replies=['accepted'],heartbeats=[False,False,True,True])
    assert requests==[4] and statuses==['unavailable','unavailable','accepted','accepted']


def test_retry_cap(monkeypatch,database):
    requests,statuses=simulate(monkeypatch,database,replies=['busy']*5,heartbeats=[True]*20)
    assert requests==[0,2,6,14,30] and statuses[-1]=='retry_exhausted'


@pytest.mark.parametrize('terminal',['blocked','unknown'])
def test_no_retry_after_block_or_uncertain_delivery(monkeypatch,database,terminal):
    requests,statuses=simulate(monkeypatch,database,replies=[terminal],heartbeats=[True]*20)
    assert requests==[0] and statuses==[terminal]*20


def test_accepted_disablement_never_replays(monkeypatch,database):
    requests,statuses=simulate(monkeypatch,database,replies=['accepted'],heartbeats=[True]*4,disable_at=[1],enable_at=[2])
    assert requests==[0] and statuses==['accepted','disabled','idle','idle']


def test_accepted_disconnection_never_replays(monkeypatch,database):
    requests,statuses=simulate(monkeypatch,database,replies=['accepted'],heartbeats=[True,False,True,True])
    assert requests==[0] and statuses==['accepted','unavailable','idle','idle']


def test_disabled_before_retry_pauses_attempt(monkeypatch,database):
    requests,statuses=simulate(monkeypatch,database,replies=['busy','accepted'],heartbeats=[True]*5,disable_at=[1],enable_at=[3])
    assert requests==[0,6] and statuses==['busy','disabled','disabled','accepted','accepted']


def test_symlink_loop_database_disabled(tmp_path):
    path=tmp_path/'loop'
    path.symlink_to(path)
    assert availability.availability_token(path,'nonce')==availability.DISABLED


def test_connection_refused_is_safe_to_retry(tmp_path,monkeypatch):
    monkeypatch.setattr(bridge,'_endpoint',lambda:(tmp_path/'missing.sock',os.getuid()))
    assert asyncio.run(bridge.request_startup())=='unavailable'


@pytest.mark.parametrize('reply,expected',[(b'A','accepted'),(b'B','busy'),(b'D','blocked'),(b'X','unknown'),(b'','unknown')])
def test_reply_classification_real_socket(tmp_path,monkeypatch,reply,expected):
    path=tmp_path/'sock'
    monkeypatch.setattr(bridge,'_endpoint',lambda:(path,os.getuid()))
    async def run():
        async def handler(reader,writer):
            assert await reader.readexactly(1)==b'S'
            writer.write(reply)
            await writer.drain()
            writer.close()
            await writer.wait_closed()
        async with await asyncio.start_unix_server(handler,path):
            assert await bridge.request_startup()==expected
    asyncio.run(run())


def test_reply_timeout_after_submission_is_unknown(tmp_path,monkeypatch):
    path=tmp_path/'sock'
    monkeypatch.setattr(bridge,'_endpoint',lambda:(path,os.getuid()))
    async def run():
        finished=asyncio.Event()
        async def handler(reader,writer):
            assert await reader.readexactly(1)==b'S'
            await reader.read()
            writer.close()
            await writer.wait_closed()
            finished.set()
        async with await asyncio.start_unix_server(handler,path):
            assert await bridge.request_startup()=='unknown'
            await asyncio.wait_for(finished.wait(),2)
    asyncio.run(run())
