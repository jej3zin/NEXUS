from datetime import datetime, timedelta, timezone
import sqlite3
from uuid import uuid4

import pytest

from nexus.guardian import RuntimeGuardian, Policy
from nexus import selfdev_learning as learning

NOW = datetime(2026, 11, 30, 21, tzinfo=timezone.utc)


@pytest.fixture
def case(tmp_path):
    path = tmp_path / 'nexus.db'
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({'learning.write','guardian.stop','guardian.resume'})))
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE agent_availability (kind TEXT, name TEXT, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), PRIMARY KEY(kind,name))')
        db.execute('CREATE TABLE learning_proposals (id TEXT PRIMARY KEY, kind TEXT NOT NULL, content TEXT NOT NULL, source TEXT NOT NULL, confidence REAL NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL, reviewed_at TEXT, review_note TEXT)')
        db.execute('CREATE TABLE memories (id TEXT PRIMARY KEY, content TEXT NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL)')
    return path, guardian


def report(revision='a'*40, failed='backend', ended=NOW):
    return dict(session=str(uuid4()), revision=revision, state='failed',
                checks={failed:'failed'}, started=(ended-timedelta(seconds=1)).isoformat(),
                ended=ended.isoformat(), output='untrusted private log')


def rows(case):
    with sqlite3.connect(case[0]) as db:
        return db.execute('SELECT id,kind,content,source,state FROM learning_proposals').fetchall()


def observe(case, reports, **kwargs):
    return learning.observe_failures(*case, reports, now=NOW, **kwargs)


def test_pending_observation_only(case):
    row = report()
    assert observe(case,[row]) == 1
    _, kind, content, source, state = rows(case)[0]
    assert kind == 'experience' and state == 'pending'
    assert 'backend' in content and 'A causa não foi estabelecida' in content
    assert row['revision'] in content and 'private log' not in content
    assert source == learning.PREFIX + row['session']
    with sqlite3.connect(case[0]) as db:
        assert db.execute('SELECT COUNT(*) FROM memories').fetchone() == (0,)


def test_deduplicate_across_sessions_and_reviews(case):
    assert observe(case,[report()]) == 1
    with sqlite3.connect(case[0]) as db:
        db.execute("UPDATE learning_proposals SET state='rejected'")
    assert observe(case,[report()]) == 0
    assert observe(case,[report(failed='frontend')]) == 1
    assert observe(case,[report(revision='b'*40)]) == 1
    assert len(rows(case)) == 3


@pytest.mark.parametrize('state', ['incomplete','blocked','cancelled','passed'])
def test_nonfailure_not_learned(case, state):
    row = report()
    row['state'] = state
    row['checks'] = {k:'passed' for k in learning.CHECKS} if state == 'passed' else {}
    assert observe(case,[row]) == 0
    assert not rows(case)


def test_expired_and_future_not_learned(case):
    assert observe(case,[report(ended=NOW-timedelta(days=8)),report(ended=NOW+timedelta(seconds=1))]) == 0


@pytest.mark.parametrize('kind,name',[('area','coding'),('agent','developer')])
def test_disabled_developer(case,kind,name):
    with sqlite3.connect(case[0]) as db:
        db.execute('INSERT INTO agent_availability VALUES (?,?,0)',(kind,name))
    assert observe(case,[report()]) == 0
    assert not rows(case)


def test_guardian_denial(case):
    case[1].set_stopped(True)
    with pytest.raises(PermissionError):
        observe(case,[report()])
    assert not rows(case)


def test_bounded_and_idempotent(case):
    reports = [report(revision=f'{i:040x}') for i in range(20)]
    assert observe(case,reports) == 3
    for _ in range(8):
        observe(case,reports)
    assert len(rows(case)) == 20
    assert observe(case,[report(revision='f'*40)]) == 0


def test_cancel_rolls_back(case):
    count = 0
    def cancelled():
        nonlocal count
        count += 1
        return count >= 4
    with pytest.raises(PermissionError):
        observe(case,[report()],cancelled=cancelled)
    assert not rows(case)


def test_invalid_report_rejected(case):
    row = report()
    row['state']='passed'
    with pytest.raises(ValueError):
        observe(case,[row])
    assert not rows(case)


def test_repeat_does_not_fill_guardian_audit(case):
    observe(case,[report()])
    before = len(case[1].audit())
    assert observe(case,[report()]) == 0
    assert len(case[1].audit()) == before


def test_watcher_uses_local_reports(case, monkeypatch):
    import asyncio
    from threading import Event
    stop = Event()
    row = report(ended=datetime.now(timezone.utc))
    async def fetch():
        return [row]
    original = learning.observe_failures
    def record(*args, **kwargs):
        result = original(*args, **kwargs)
        stop.set()
        return result
    monkeypatch.setattr(learning, 'request_reports', fetch)
    monkeypatch.setattr(learning, 'observe_failures', record)
    asyncio.run(asyncio.wait_for(learning.watch_learning(*case, stop), timeout=3))
    assert len(rows(case)) == 1


def test_diagnostic_hint_uses_fixed_text(case):
    row = report()
    row['diagnostics'] = {'python-tests':'timeout'}
    assert observe(case,[row]) == 1
    content = rows(case)[0][2]
    assert 'python-tests: timeout' in content
    assert 'A causa não foi estabelecida' in content
    assert 'medição de tempo e recursos' in content
    assert 'private log' not in content
