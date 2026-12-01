from hashlib import sha256
import os

import pytest

from nexus import selfdev_startup_daemon as daemon
from nexus.selfdev_startup import StartupJournal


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
    inbox = daemon.create_inbox(settings, stop)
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
        daemon.create_inbox(settings, Event())
    assert not (settings.storage / 'guardian.db').exists()


def test_inbox_reports_durable_results(case, monkeypatch):
    from threading import Event
    monkeypatch.setattr(daemon, 'check_maintenance_boundary', lambda **kwargs: None)
    inbox = daemon.create_inbox(daemon.parse_settings(case), Event())
    inbox.validate()
    results = inbox.reports()
    assert len(results) == 1 and results[0]['state'] == 'incomplete'
    assert results[0]['revision'] == case['revision']
