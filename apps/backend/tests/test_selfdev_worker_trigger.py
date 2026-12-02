from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
import os

import pytest

from nexus import selfdev_worker_trigger as trigger
from nexus import selfdev_worker_entry as entry
from nexus.selfdev_dependency_manifest import LOCKS, PREFIXES


@pytest.fixture
def case(tmp_path, monkeypatch):
    uid = os.getuid()
    maintenance = uid or 1000
    worker = maintenance + 1
    digest = sha256(b'source').hexdigest()
    manifest = {name: digest for name in LOCKS.values()}
    job = entry.parse_job(dict(enabled=True, application_uid=worker+1,
                               maintenance_uid=maintenance, worker_uid=worker,
                               session=str(uuid4()), revision='a'*40, manifest=manifest, runtime_sha256='b'*64,
                               dependencies={group: {'lock_sha256': digest, 'entries': {'file': 'f:'+digest+':-'}} for group in PREFIXES}))
    root = tmp_path / 'requests'
    root.mkdir()
    root.chmod(0o2750)
    source = tmp_path / 'source'
    for name in manifest:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'source')
    monkeypatch.setattr(trigger, '_directory', lambda path, owner: (Path(path), root.stat().st_gid))
    monkeypatch.setattr(trigger.os, 'getresuid', lambda: (maintenance,)*3)
    settings = SimpleNamespace(application_uid=job.application_uid, maintenance_uid=maintenance,
                               worker_uid=worker, revision=job.revision, manifest=job.manifest, source=source)
    monkeypatch.setattr(entry, 'load_job', lambda: job)
    return job, root, settings


def test_signal_once_and_exact_worker_binding(case, monkeypatch):
    job, root, _ = case
    assert trigger.publish_request(job, root=root, authorize=lambda: None)
    if os.getuid() == 0:
        os.chown(root/trigger.NAME, job.maintenance_uid, -1)
    prior = (root/trigger.NAME).stat().st_ino
    assert not trigger.publish_request(job, root=root, authorize=lambda: None)
    assert (root/trigger.NAME).stat().st_ino == prior
    if os.getuid() == 0:
        os.chown(root/trigger.NAME, job.maintenance_uid, -1)
    monkeypatch.setattr(trigger.os, 'getresuid', lambda: (job.worker_uid,)*3)
    trigger.require_request(job, root=root)
    with pytest.raises(PermissionError):
        trigger.require_request(replace(job, revision='b'*40), root=root)


def test_wrong_identity_cannot_publish(case, monkeypatch):
    job, root, _ = case
    monkeypatch.setattr(trigger.os, 'getresuid', lambda: (job.application_uid,)*3)
    with pytest.raises(PermissionError):
        trigger.publish_request(job, root=root, authorize=lambda: None)
    assert not list(root.iterdir())


def test_revocation_during_publish(case):
    job, root, _ = case
    calls = []
    def auth():
        calls.append(1)
        if len(calls) == 2:
            raise PermissionError('revoked')
    with pytest.raises(PermissionError):
        trigger.publish_request(job, root=root, authorize=auth)
    assert not list(root.iterdir())


def test_session_cannot_change(case):
    job, root, _ = case
    trigger.publish_request(job, root=root, authorize=lambda: None)
    if os.getuid() == 0:
        os.chown(root/trigger.NAME, job.maintenance_uid, -1)
    with pytest.raises(ValueError):
        trigger.publish_request(replace(job, revision='b'*40), root=root, authorize=lambda: None)


@pytest.mark.parametrize('field', ['revision','worker_uid','manifest'])
def test_unmatched_policy_does_not_signal(case, monkeypatch, field):
    job, _, settings = case
    setattr(settings, field, None)
    monkeypatch.setattr(trigger, 'publish_request', lambda *a, **k: pytest.fail('unexpected publication'))
    with pytest.raises(PermissionError):
        trigger.signal_approved_job(settings, authorize=lambda: None)


def test_source_change_prevents_signal(case, monkeypatch):
    job, _, settings = case
    (settings.source / next(iter(dict(job.manifest)))).write_bytes(b'tampered')
    monkeypatch.setattr(trigger, 'publish_request', lambda *a, **k: pytest.fail('unexpected publication'))
    with pytest.raises(PermissionError):
        trigger.signal_approved_job(settings, authorize=lambda: None)


def test_matching_source_signals_approved_job(case, monkeypatch):
    job, _, settings = case
    seen = []
    monkeypatch.setattr(trigger, 'publish_request', lambda value, **k: seen.append(value) or True)
    assert trigger.signal_approved_job(settings, authorize=lambda: None)
    assert seen == [job]


def test_worker_main_requires_request_before_execution(case, monkeypatch):
    def deny(job):
        raise PermissionError('no matching request')
    monkeypatch.setattr(entry, 'require_request', deny)
    monkeypatch.setattr(entry, 'run_job', lambda *a: pytest.fail('unexpected execution'))
    with pytest.raises(PermissionError):
        entry.main()


def test_legacy_job_cannot_publish_or_signal(case, monkeypatch):
    job, root, settings = case
    legacy = replace(job, runtime_sha256=None)
    with pytest.raises(PermissionError, match='Approved runtime digest'):
        trigger.publish_request(legacy, root=root, authorize=lambda: None)
    assert not list(root.iterdir())
    monkeypatch.setattr(entry, 'load_job', lambda: legacy)
    monkeypatch.setattr(trigger, 'inspect_manifest', lambda *a, **k: pytest.fail('Unapproved job reached source inspection'))
    with pytest.raises(PermissionError, match='Approved runtime digest'):
        trigger.signal_approved_job(settings, authorize=lambda: None)
