from pathlib import Path
from uuid import uuid4

import pytest

from nexus.selfdev_startup import CHECKS, StartupJournal
from nexus.selfdev_startup_runner import exclusive_session, run_startup, ACTION

REV = 'a' * 40


class Guardian:
    def __init__(self, allowed=True):
        self.allowed = allowed

    def require(self, action):
        assert action == ACTION
        if not self.allowed:
            raise PermissionError(action)


@pytest.fixture
def journal(tmp_path):
    return StartupJournal(tmp_path / 'journal.db')


def sid():
    return str(uuid4())


def all_checks():
    return {name: lambda: 'passed' for name in CHECKS}


def test_pass_and_persist(journal):
    session = sid()
    result = run_startup(journal, Guardian(), session, REV, all_checks())
    assert result['state'] == 'passed'
    assert journal.recent_results() == [result]
    assert run_startup(journal, Guardian(), session, REV, all_checks()) is None


def test_missing_and_exception(journal):
    def broken():
        raise RuntimeError('broken')
    result = run_startup(journal, Guardian(), sid(), REV, {'backend': broken})
    assert result['state'] == 'incomplete'
    assert set(result['checks'].values()) == {'unavailable'}


def test_failure(journal):
    checks = all_checks()
    checks['frontend'] = lambda: 'failed'
    assert run_startup(journal, Guardian(), sid(), REV, checks)['state'] == 'failed'


def test_guardian_stops_after_check(journal):
    guardian = Guardian()
    def stop():
        guardian.allowed = False
        return 'passed'
    checks = all_checks()
    checks['integrity'] = stop
    report = run_startup(journal, guardian, sid(), REV, checks)
    assert report['state'] == 'blocked'
    assert report['checks'] == {'integrity': 'passed'}


def test_cancelled(journal):
    result = run_startup(journal, Guardian(), sid(), REV, all_checks(), cancelled=lambda: True)
    assert result is None
    assert journal.running() is None and journal.recent_results() == []


def test_competing_worker(journal):
    with exclusive_session(journal.database) as acquired:
        assert acquired
        assert run_startup(journal, Guardian(), sid(), REV, all_checks()) is None
    assert journal.recent_results() == []


def test_recover_interrupted(journal):
    old = sid()
    with exclusive_session(journal.database) as acquired:
        assert acquired
        journal.start(old, REV)
        journal.record_check(old, 'backend', 'failed')
    result = run_startup(journal, Guardian(), sid(), REV, all_checks())
    assert result['state'] == 'passed'
    assert journal.get(old)['state'] == 'failed'
    assert journal.get(old)['checks'] == {'backend': 'failed'}
    assert len(journal.recent_results()) == 2


def test_progress_cannot_be_rewritten(journal):
    session = sid()
    journal.start(session, REV)
    journal.record_check(session, 'backend', 'failed')
    with pytest.raises(ValueError):
        journal.record_check(session, 'backend', 'passed')
    with pytest.raises(ValueError):
        journal.finish(session, dict.fromkeys(CHECKS, 'passed'))
    assert journal.get(session)['checks'] == {'backend': 'failed'}


def test_unsafe_lock(journal):
    (journal.database.parent / 'startup.lock').symlink_to(journal.database)
    with pytest.raises(OSError):
        run_startup(journal, Guardian(), sid(), REV, all_checks())
    assert journal.running() is None


def test_invalid_limit(journal):
    for value in (0, 101, True, '20'):
        with pytest.raises(ValueError):
            journal.recent_results(value)


@pytest.mark.parametrize('cancel', [True, False])
def test_revoked_admission_preserves_abandoned_session(journal, cancel):
    old, new = sid(), sid()
    journal.start(old, REV)
    journal.record_check(old, 'backend', 'failed')
    prior = journal.get(old)
    guard = Guardian(allowed=cancel)
    if cancel:
        assert run_startup(journal, guard, new, REV, all_checks(), cancelled=lambda: True) is None
    else:
        with pytest.raises(PermissionError):
            run_startup(journal, guard, new, REV, all_checks())
    assert journal.running() == prior and journal.recent_results() == []
    with pytest.raises(KeyError):
        journal.get(new)


def test_revocation_during_abandoned_lookup(journal, monkeypatch):
    old = sid()
    journal.start(old, REV)
    guard = Guardian()
    original = journal.running

    def lookup():
        result = original()
        guard.allowed = False
        return result

    monkeypatch.setattr(journal, 'running', lookup)
    with pytest.raises(PermissionError):
        run_startup(journal, guard, sid(), REV, all_checks())
    assert original()['session'] == old and journal.recent_results() == []


def test_cancellation_after_recovery_prevents_new_session(journal, monkeypatch):
    old, new = sid(), sid()
    journal.start(old, REV)
    stopped = False
    original = journal.finish

    def finish(*args, **kwargs):
        nonlocal stopped
        result = original(*args, **kwargs)
        stopped = True
        return result

    monkeypatch.setattr(journal, 'finish', finish)
    assert run_startup(journal, Guardian(), new, REV, all_checks(), cancelled=lambda: stopped) is None
    assert journal.get(old)['state'] == 'cancelled' and journal.running() is None
    with pytest.raises(KeyError):
        journal.get(new)


@pytest.mark.parametrize('cancel', [True, False])
def test_final_storage_check_revocation_is_not_a_pass(journal, cancel):
    guard = Guardian()
    stopped = False
    writes = []

    def before_write():
        nonlocal stopped
        writes.append(1)
        if len(writes) == len(CHECKS) + 3:
            if cancel:
                stopped = True
            else:
                guard.allowed = False

    result = run_startup(journal, guard, sid(), REV, all_checks(),
                         cancelled=lambda: stopped, before_write=before_write)
    assert result['state'] == ('cancelled' if cancel else 'blocked')
    assert result['checks'] == dict.fromkeys(CHECKS, 'passed')
    assert journal.recent_results() == [result]
