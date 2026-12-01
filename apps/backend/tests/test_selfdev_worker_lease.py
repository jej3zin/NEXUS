import asyncio
from dataclasses import dataclass, replace

import pytest

from nexus import selfdev_worker_lease as lease
from nexus import selfdev_startup_bridge as bridge


@dataclass(frozen=True)
class Job:
    maintenance_uid: int = 1000
    worker_uid: int = 1001
    session: str = 'session'
    revision: str = 'a'*40


def test_grant_requires_matching_token_and_request(monkeypatch):
    job = Job()
    grant = lease.WorkerGrant()
    monkeypatch.setattr(lease, '_directory', lambda *a: (None, None))
    monkeypatch.setattr(lease, '_read', lambda *a: lease._payload(job))
    with pytest.raises(PermissionError):
        grant.require(lease.job_token(job))
    grant.arm(job, lambda: None)
    with pytest.raises(PermissionError):
        grant.require(lease.job_token(replace(job, revision='b'*40)))
    grant.require(lease.job_token(job))
    monkeypatch.setattr(lease, '_read', lambda *a: b'changed')
    with pytest.raises(PermissionError):
        grant.require(lease.job_token(job))
    monkeypatch.setattr(lease, '_read', lambda *a: lease._payload(job))
    with pytest.raises(PermissionError):
        grant.require(lease.job_token(job))


def test_authorization_loss_latched(monkeypatch):
    job = Job()
    grant = lease.WorkerGrant()
    state = {'allowed': True}
    def authorize():
        if not state['allowed']:
            raise PermissionError('stop')
    monkeypatch.setattr(lease, '_directory', lambda *a: (None, None))
    monkeypatch.setattr(lease, '_read', lambda *a: lease._payload(job))
    grant.arm(job, authorize)
    grant.require(lease.job_token(job))
    state['allowed'] = False
    with pytest.raises(PermissionError):
        grant.require(lease.job_token(job))
    state['allowed'] = True
    with pytest.raises(PermissionError):
        grant.require(lease.job_token(job))


def test_real_socket_lease_and_revocation(tmp_path, monkeypatch):
    job = Job()
    path = tmp_path/'lease.sock'
    monkeypatch.setattr(lease, '_endpoint', lambda: (path, job.maintenance_uid))
    monkeypatch.setattr(lease, '_peer_uid', lambda sock: job.maintenance_uid)
    monkeypatch.setattr(bridge, '_peer_uid', lambda sock: job.worker_uid)
    now = [0.0]
    monkeypatch.setattr(lease, 'monotonic', lambda: now[0])
    received = []
    def authorize(token):
        received.append(token)
        if len(received) > 1:
            raise PermissionError('revoked')
    async def run():
        inbox = bridge.StartupInbox(application_uid=1002, validate=lambda: pytest.fail('worker must not start inspection'),
                                    authorize=lambda: None, worker_uid=job.worker_uid, lease=authorize)
        async with await asyncio.start_unix_server(inbox.handle, path):
            client = lease.WorkerLease(job)
            assert not await asyncio.to_thread(client.cancelled)
            assert not await asyncio.to_thread(client.cancelled)
            now[0] += 2
            assert await asyncio.to_thread(client.cancelled)
            now[0] += 2
            assert await asyncio.to_thread(client.cancelled)
            assert received == [lease.job_token(job)]*2
            assert inbox.active is None
    asyncio.run(run())


def test_unavailable_daemon_fails_closed(tmp_path, monkeypatch):
    job = Job()
    monkeypatch.setattr(lease, '_endpoint', lambda: (tmp_path/'missing.sock', job.maintenance_uid))
    client = lease.WorkerLease(job)
    assert client.cancelled()
    assert client.revoked


def test_mismatched_daemon_owner(monkeypatch):
    job = Job()
    monkeypatch.setattr(lease, '_endpoint', lambda: ('unused', job.worker_uid))
    assert lease.WorkerLease(job).cancelled()


def test_wrong_peer_cannot_request_lease(tmp_path, monkeypatch):
    job = Job()
    path = tmp_path/'lease.sock'
    monkeypatch.setattr(lease, '_endpoint', lambda: (path, job.maintenance_uid))
    monkeypatch.setattr(lease, '_peer_uid', lambda sock: job.maintenance_uid)
    monkeypatch.setattr(bridge, '_peer_uid', lambda sock: 1003)
    async def run():
        inbox = bridge.StartupInbox(application_uid=1002, validate=lambda: None, authorize=lambda: None,
                                    worker_uid=job.worker_uid, lease=lambda token: pytest.fail('unauthorized peer'))
        async with await asyncio.start_unix_server(inbox.handle, path):
            assert await asyncio.to_thread(lease.WorkerLease(job).cancelled)
    asyncio.run(run())
