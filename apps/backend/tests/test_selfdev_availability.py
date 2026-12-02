import asyncio
import sqlite3

import pytest

from nexus import selfdev_availability as availability
from nexus import selfdev_startup_bridge as bridge


def test_gate_requires_fresh_signal(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(availability, 'monotonic', lambda: now[0])
    gate = availability.AvailabilityGate()
    with pytest.raises(PermissionError):
        gate.require()
    gate.update(b'a'*64)
    ticket = gate.require()
    now[0] += 2
    gate.update(b'a'*64)
    assert gate.require(ticket) == ticket
    now[0] += availability.TTL
    assert gate.cancelled(ticket)
    gate.update(b'a'*64)
    assert gate.cancelled(ticket)
    assert gate.require() != ticket


def test_disable_reenable_and_ticket_change():
    gate = availability.AvailabilityGate()
    gate.update(b'a'*64)
    ticket = gate.require()
    gate.update(availability.DISABLED)
    assert gate.cancelled(ticket)
    gate.update(b'a'*64)
    assert gate.cancelled(ticket)
    second = gate.require()
    gate.update(b'b'*64)
    assert gate.cancelled(second)
    with pytest.raises(ValueError):
        gate.update(b'invalid')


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


@pytest.mark.parametrize('kind,name',[('area','coding'),('agent','developer')])
def test_preferences_and_generation(database, kind, name):
    token = availability.availability_token(database, 'nonce')
    assert token != availability.DISABLED
    with sqlite3.connect(database) as db:
        db.execute('INSERT INTO agent_availability VALUES(?,?,0)', (kind,name))
        db.execute("INSERT INTO agent_availability_epoch VALUES('developer',1)")
    assert availability.availability_token(database,'nonce') == availability.DISABLED
    with sqlite3.connect(database) as db:
        db.execute('UPDATE agent_availability SET enabled=1')
    assert availability.availability_token(database,'nonce') != token


def test_guardian_stop_resume_changes_token(database):
    token = availability.availability_token(database,'nonce')
    with sqlite3.connect(database) as db:
        db.execute('UPDATE guardian_state SET stopped=1')
        db.execute("INSERT INTO guardian_audit VALUES(1,'guardian.stop','allow')")
    assert availability.availability_token(database,'nonce') == availability.DISABLED
    with sqlite3.connect(database) as db:
        db.execute('UPDATE guardian_state SET stopped=0')
    assert availability.availability_token(database,'nonce') != token


def test_missing_db_is_disabled(tmp_path):
    assert availability.availability_token(tmp_path/'missing.db','nonce') == availability.DISABLED
    assert not (tmp_path/'missing.db').exists()


def test_heartbeat_real_socket_does_not_execute(tmp_path, monkeypatch):
    path = tmp_path/'socket'
    import os
    uid = os.getuid()+1
    monkeypatch.setattr(bridge,'_endpoint',lambda:(path,uid))
    monkeypatch.setattr(bridge,'_peer_uid',lambda sock:uid)
    gate = availability.AvailabilityGate()
    async def run():
        inbox = bridge.StartupInbox(application_uid=uid, validate=lambda:pytest.fail('heartbeat cannot launch'),
                                    authorize=gate.require, availability=gate.update)
        async with await asyncio.start_unix_server(inbox.handle,path):
            assert await bridge.send_availability(b'a'*64)
            ticket = gate.require()
            assert await bridge.send_availability(availability.DISABLED)
            assert gate.cancelled(ticket)
            assert inbox.active is None
    asyncio.run(run())


def test_watcher_signals_before_start_and_withdraws_on_exit(database, monkeypatch):
    sent, statuses, requests = [], [], []
    async def send(token):
        sent.append(token)
        return True
    async def request():
        assert sent[-1] != availability.DISABLED
        requests.append(1)
        return 'accepted'
    async def sleep(seconds):
        if len(sent) == 1:
            with sqlite3.connect(database) as db:
                db.execute("INSERT INTO agent_availability VALUES('agent','developer',0)")
        elif len(sent) == 2:
            with sqlite3.connect(database) as db:
                db.execute("UPDATE agent_availability SET enabled=1")
                db.execute("INSERT INTO agent_availability_epoch VALUES('developer',1)")
        else:
            raise asyncio.CancelledError()
    monkeypatch.setattr(bridge,'send_availability',send)
    monkeypatch.setattr(bridge,'request_startup',request)
    monkeypatch.setattr(availability.asyncio,'sleep',sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(availability.watch_availability(database,statuses.append))
    assert sent[0] != sent[2] and sent[1] == sent[3] == availability.DISABLED
    assert statuses == ['accepted','disabled','idle'] and requests == [1]
