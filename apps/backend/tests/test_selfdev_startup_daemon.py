from hashlib import sha256
import os

import pytest

from nexus import selfdev_startup_daemon as daemon
from nexus.selfdev_startup import StartupJournal


def ready_inbox(settings, stop):
    inbox = daemon.create_inbox(settings, stop)
    inbox.availability(b'a'*64)
    return inbox


@pytest.fixture
def case(tmp_path):
    storage = tmp_path / 'private'
    storage.mkdir(mode=0o700)
    (storage / 'startup.db').touch(mode=0o600)
    source = tmp_path / 'source'
    name = 'apps/backend/nexus/main.py'
    path = source / name
    path.parent.mkdir(parents=True)
    content = b'raise RuntimeError("must not execute")'
    path.write_bytes(content)
    return dict(enabled=True, application_uid=os.getuid()+1, maintenance_uid=os.getuid()+2,
                storage=str(storage), source=str(source), revision='a'*40,
                manifest={name: sha256(content).hexdigest()})


@pytest.mark.parametrize('key,value', [('enabled', False), ('application_uid', True),
                                      ('maintenance_uid', 0), ('revision', 'bad'), ('manifest', {})])
def test_reject_invalid_settings(case, key, value):
    case[key] = value
    with pytest.raises(ValueError):
        daemon.parse_settings(case)


def test_same_identity_and_overlap(case):
    with pytest.raises(ValueError):
        daemon.parse_settings(dict(case, application_uid=case['maintenance_uid']))
    with pytest.raises(ValueError):
        daemon.parse_settings(dict(case, source=case['storage']))


def test_config_cannot_inject_commands(case):
    with pytest.raises(ValueError):
        daemon.parse_settings(dict(case, command=['sh']))


@pytest.mark.parametrize('modified,expected', [(False, 'incomplete'), (True, 'failed')])
def test_inbox_persists_real_source_result(case, monkeypatch, modified, expected):
    from threading import Event
    from pathlib import Path
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    settings = daemon.parse_settings(case)
    if modified:
        (settings.source / next(iter(case['manifest']))).write_bytes(b'modified')
    stop = Event()
    inbox = ready_inbox(settings, stop)
    inbox.validate()
    reports = StartupJournal(Path(case['storage']) / 'startup.db').recent_results()
    assert len(reports) == 1 and reports[0]['revision'] == case['revision']
    assert reports[0]['state'] == expected
    stop.set()
    with pytest.raises(PermissionError):
        inbox.authorize()


def test_boundary_precedes_guardian_creation(case, monkeypatch):
    from threading import Event
    def deny(**kwargs):
        raise PermissionError('wrong identity')
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', deny)
    settings = daemon.parse_settings(case)
    with pytest.raises(PermissionError):
        ready_inbox(settings, Event())
    assert not (settings.storage / 'guardian.db').exists()


def test_inbox_reports_durable_results(case, monkeypatch):
    from threading import Event
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    inbox = ready_inbox(daemon.parse_settings(case), Event())
    inbox.validate()
    results = inbox.reports()
    assert len(results) == 1 and results[0]['state'] == 'incomplete'
    assert results[0]['revision'] == case['revision']


def test_independent_worker_reports_join_timeline(case, monkeypatch):
    from threading import Event
    from uuid import uuid4
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    settings = daemon.parse_settings(dict(case, worker_uid=case['maintenance_uid']+1))
    inbox = ready_inbox(settings, Event())
    inbox.validate()
    # Supply an independently published terminal result, not a raw log.
    worker = dict(session=str(uuid4()), revision='b'*40, state='incomplete',
                  started='2026-11-30T12:00:00+00:00', ended='2026-11-30T12:00:01+00:00',
                  checks={'backend':'passed'})
    monkeypatch.setattr(daemon, 'read_results', lambda **kwargs: [worker])
    assert len(inbox.reports()) == 2
    assert worker in inbox.reports()


def test_worker_uid_must_be_distinct(case):
    with pytest.raises(ValueError):
        daemon.parse_settings(dict(case, worker_uid=case['application_uid']))


def test_missing_worker_export_keeps_inspection(case, monkeypatch):
    from threading import Event
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    settings = daemon.parse_settings(dict(case, worker_uid=case['maintenance_uid']+1))
    inbox = ready_inbox(settings, Event())
    inbox.validate()
    def missing(**kwargs):
        raise FileNotFoundError()
    monkeypatch.setattr(daemon, 'read_results', missing)
    assert len(inbox.reports()) == 1


def test_automatic_worker_requires_opt_in_and_uid(case, monkeypatch):
    from threading import Event
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    calls = []
    def signal(settings, *, authorize, arm):
        authorize()
        calls.append(settings.revision)
    monkeypatch.setattr(daemon, 'signal_approved_job', signal)
    with pytest.raises(ValueError):
        daemon.parse_settings(dict(case, automatic_worker=True))
    worker = case['maintenance_uid'] + 1
    ready_inbox(daemon.parse_settings(dict(case, worker_uid=worker)), Event()).validate()
    assert not calls
    ready_inbox(daemon.parse_settings(dict(case, worker_uid=worker, automatic_worker=True)), Event()).validate()
    assert calls == [case['revision']]


def test_failed_inspection_does_not_trigger_worker(case, monkeypatch):
    from threading import Event
    from pathlib import Path
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    monkeypatch.setattr(daemon, 'signal_approved_job', lambda *a, **k: pytest.fail('unexpected request'))
    (Path(case['source']) / next(iter(case['manifest']))).write_bytes(b'changed')
    settings = daemon.parse_settings(dict(case, worker_uid=case['maintenance_uid']+1, automatic_worker=True))
    ready_inbox(settings, Event()).validate()


def test_external_stop_resume_revokes_live_grant(case, monkeypatch):
    from threading import Event
    from nexus import selfdev_worker_lease as lease
    from nexus.guardian import RuntimeGuardian, Policy
    from pathlib import Path
    from dataclasses import dataclass
    @dataclass(frozen=True)
    class Approved:
        maintenance_uid: int
        session: str = 'test'
        revision: str = 'a'*40
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    settings = daemon.parse_settings(dict(case, worker_uid=case['maintenance_uid']+1, automatic_worker=True))
    job = Approved(settings.maintenance_uid)
    monkeypatch.setattr(lease, '_directory', lambda *args: (None, None))
    monkeypatch.setattr(lease, '_read', lambda *args: lease._payload(job))
    def signal(settings, *, authorize, arm):
        authorize()
        arm(job)
    monkeypatch.setattr(daemon, 'signal_approved_job', signal)
    inbox = ready_inbox(settings, Event())
    inbox.validate()
    inbox.lease(lease.job_token(job))
    external = RuntimeGuardian(Path(case['storage'])/'guardian.db', Policy(allowed=frozenset({'guardian.stop','guardian.resume'})))
    external.set_stopped(True)
    external.set_stopped(False)
    with pytest.raises(PermissionError):
        inbox.lease(lease.job_token(job))
    with pytest.raises(PermissionError):
        inbox.lease(lease.job_token(job))


def test_missing_heartbeat_blocks_startup(case, monkeypatch):
    from threading import Event
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    inbox = daemon.create_inbox(daemon.parse_settings(case), Event())
    with pytest.raises(PermissionError):
        inbox.validate()
    assert not inbox.reports()


def test_disabled_agent_revokes_worker_grant(case, monkeypatch):
    from threading import Event
    from dataclasses import dataclass
    from nexus import selfdev_worker_lease as lease
    from nexus.selfdev_availability import DISABLED
    @dataclass(frozen=True)
    class Approved:
        maintenance_uid: int
        session: str = 'test'
        revision: str = 'a'*40
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    settings = daemon.parse_settings(dict(case, worker_uid=case['maintenance_uid']+1, automatic_worker=True))
    job = Approved(settings.maintenance_uid)
    monkeypatch.setattr(lease, '_directory', lambda *args: (None, None))
    monkeypatch.setattr(lease, '_read', lambda *args: lease._payload(job))
    monkeypatch.setattr(daemon, 'signal_approved_job', lambda settings, *, authorize, arm: arm(job))
    inbox = ready_inbox(settings, Event())
    inbox.validate()
    inbox.lease(lease.job_token(job))
    inbox.availability(DISABLED)
    inbox.availability(b'a'*64)
    with pytest.raises(PermissionError):
        inbox.lease(lease.job_token(job))
    with pytest.raises(PermissionError):
        inbox.lease(lease.job_token(job))


@pytest.mark.parametrize('change', ['disable_reenable', 'guardian_stop_resume'])
def test_prepared_request_cannot_rebind_after_revocation(case, monkeypatch, change):
    from threading import Event
    from nexus.guardian import RuntimeGuardian, Policy
    from nexus.selfdev_availability import DISABLED
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    settings = daemon.parse_settings(case)
    inbox = ready_inbox(settings, Event())
    accepted = inbox.prepare()
    if change == 'disable_reenable':
        inbox.availability(DISABLED)
        inbox.availability(b'a'*64)
    else:
        external = RuntimeGuardian(settings.storage/'guardian.db',
                                   Policy(allowed=frozenset({'guardian.stop','guardian.resume'})))
        external.set_stopped(True)
        external.set_stopped(False)
    with pytest.raises(PermissionError):
        accepted()
    assert not inbox.reports()
    inbox.prepare()()
    assert len(inbox.reports()) == 1
