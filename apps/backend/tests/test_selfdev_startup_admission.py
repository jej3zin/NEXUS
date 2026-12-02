import asyncio
import os
from threading import Event
from types import SimpleNamespace

import pytest

from nexus import selfdev_startup_admission as admission
from nexus import selfdev_availability as availability
from nexus import selfdev_startup_bridge as bridge

ACTION = 'selfdev.startup.validate'


@pytest.fixture
def case():
    gate = availability.AvailabilityGate()
    gate.update(b'a'*64)
    guardian = SimpleNamespace(epoch=0)
    stop = Event()

    class Service:
        generation = 0
        denied = False

        def _stop_generation(self):
            if self.denied:
                raise PermissionError('stopped')
            return self.generation

        def require(self, action):
            assert action == ACTION
            self._stop_generation()

    return Service(), guardian, gate, stop


def capture(case):
    return admission.capture_admission(*case, ACTION)


def check(case, ticket):
    admission.require_admission(ticket, *case, ACTION)


@pytest.mark.parametrize('change', ['disable_reenable', 'token', 'external_stop_resume', 'epoch', 'stop', 'denied'])
def test_old_admission_revoked(case, change):
    service, guardian, gate, stop = case
    ticket = capture(case)
    check(case, ticket)
    if change == 'disable_reenable':
        gate.update(availability.DISABLED)
        gate.update(b'a'*64)
    elif change == 'token':
        gate.update(b'b'*64)
    elif change == 'external_stop_resume':
        service.generation += 1
    elif change == 'epoch':
        guardian.epoch += 1
    elif change == 'stop':
        stop.set()
    else:
        service.denied = True
    assert admission.admission_cancelled(ticket, *case)
    with pytest.raises(PermissionError):
        check(case, ticket)


def test_heartbeat_refresh_does_not_revoke(case):
    ticket = capture(case)
    case[2].update(b'a'*64)
    check(case, ticket)


def test_expired_admission_cannot_be_reused(case, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(availability, 'monotonic', lambda: now[0])
    case[2].update(b'a'*64)
    ticket = capture(case)
    now[0] += availability.TTL
    case[2].update(b'a'*64)
    with pytest.raises(PermissionError):
        check(case, ticket)
    check(case, capture(case))


def test_revocation_during_permission_check(case, monkeypatch):
    ticket = capture(case)
    monkeypatch.setattr(case[0], 'require', lambda action: case[2].update(b'b'*64))
    with pytest.raises(PermissionError):
        check(case, ticket)


def test_socket_binds_admission_before_thread_starts(case, tmp_path, monkeypatch):
    path = tmp_path/'sock'
    uid = os.getuid()+1
    monkeypatch.setattr(bridge, '_endpoint', lambda: (path, uid))
    monkeypatch.setattr(bridge, '_peer_uid', lambda sock: uid)
    seen = []

    def prepare():
        ticket = capture(case)
        def validate():
            check(case, ticket)
            seen.append(ticket)
        return validate

    async def run():
        inbox = bridge.StartupInbox(application_uid=uid, authorize=lambda: capture(case),
            validate=lambda: pytest.fail('unbound validation'), prepare=prepare, availability=case[2].update)
        original = inbox._run
        release = asyncio.Event()
        async def delayed(validation):
            await release.wait()
            await original(validation)
        inbox._run = delayed
        async with await asyncio.start_unix_server(inbox.handle, path):
            assert await bridge.request_startup() == 'accepted'
            assert await bridge.request_startup() == 'busy'
            assert await bridge.send_availability(availability.DISABLED)
            assert await bridge.send_availability(b'a'*64)
            release.set()
            await inbox.active
            assert not seen
            assert await bridge.request_startup() == 'accepted'
            await inbox.active
            assert len(seen) == 1
    asyncio.run(run())


def test_denied_prepare_returns_blocked(tmp_path, monkeypatch):
    path = tmp_path/'sock'
    uid = os.getuid()+1
    monkeypatch.setattr(bridge, '_endpoint', lambda: (path, uid))
    monkeypatch.setattr(bridge, '_peer_uid', lambda sock: uid)
    def denied():
        raise PermissionError('revoked')
    async def run():
        inbox = bridge.StartupInbox(application_uid=uid, authorize=lambda: None,
            validate=lambda: pytest.fail('must not execute'), prepare=denied)
        async with await asyncio.start_unix_server(inbox.handle, path):
            assert await bridge.request_startup() == 'blocked'
            assert inbox.active is None
    asyncio.run(run())
