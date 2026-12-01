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


def test_large_job_serialized_only_when_arming(monkeypatch):
    @dataclass(frozen=True)
    class LargeJob(Job):
        dependencies: tuple = tuple((str(i), 'a'*64) for i in range(20000))

    job = LargeJob()
    payload = lease._payload(job)
    token = lease.job_token(job)
    calls, checks, reads = [], [], []
    original = lease._payload
    def serialize(value):
        calls.append(1)
        return original(value)
    def read(*args):
        reads.append(1)
        return payload
    monkeypatch.setattr(lease, '_payload', serialize)
    monkeypatch.setattr(lease, '_directory', lambda *a: (None, None))
    monkeypatch.setattr(lease, '_read', read)
    grant = lease.WorkerGrant()
    grant.arm(job, lambda: checks.append(1))
    for _ in range(100):
        grant.require(token)
    assert len(calls) == 1
    assert len(reads) == 100 and len(checks) == 202


def test_revocation_during_serialization_denies_replacement(monkeypatch):
    job = Job()
    token = lease.job_token(job)
    grant = lease.WorkerGrant()
    grant.arm(job, lambda: None)
    original = lease._payload
    allowed = True
    def serialize(value):
        nonlocal allowed
        allowed = False
        return original(value)
    def authorize():
        if not allowed:
            raise PermissionError('revoked')
    monkeypatch.setattr(lease, '_payload', serialize)
    with pytest.raises(PermissionError, match='revoked'):
        grant.arm(replace(job, revision='b'*40), authorize)
    with pytest.raises(PermissionError, match='No live job grant'):
        grant.require(token)


def test_real_request_file_rechecked_without_serializing(tmp_path, monkeypatch):
    import os
    job = Job(maintenance_uid=os.getuid())
    payload = lease._payload(job)
    token = lease.job_token(job)
    marker = tmp_path/'approved.json'
    marker.write_bytes(payload)
    marker.chmod(0o640)
    monkeypatch.setattr(lease, '_directory', lambda *a: (tmp_path, os.getgid()))
    grant = lease.WorkerGrant()
    grant.arm(job, lambda: None)
    monkeypatch.setattr(lease, '_payload', lambda *a: pytest.fail('Repeated serialization'))
    grant.require(token)
    marker.write_bytes(b'changed')
    with pytest.raises(PermissionError, match='revoked'):
        grant.require(token)
    marker.write_bytes(payload)
    with pytest.raises(PermissionError, match='No live job grant'):
        grant.require(token)


def test_explicit_revoke_clears_cached_authorization(monkeypatch):
    job = Job()
    token = lease.job_token(job)
    grant = lease.WorkerGrant()
    grant.arm(job, lambda: None)
    grant.revoke()
    monkeypatch.setattr(lease, '_read', lambda *a: pytest.fail('Revoked grant must not read'))
    with pytest.raises(PermissionError, match='No live job grant'):
        grant.require(token)
