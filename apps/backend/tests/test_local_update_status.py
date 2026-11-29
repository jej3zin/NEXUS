from datetime import datetime, timedelta, timezone
import json
import sqlite3

import pytest
from nexus.local_update_status import monitor_status, recent_events


@pytest.fixture
def state(tmp_path):
    root = tmp_path / 'state'
    root.mkdir(mode=0o700)
    return root


def report(root, **overrides):
    data = dict(state='review_required', base_sha='a'*40, head_sha='b'*40,
                dirty=True, update_available=True, network_requested=False,
                checked_at=datetime.now(timezone.utc).isoformat(), **{})
    data.update(overrides)
    path = root / 'status.json'
    path.write_text(json.dumps(data))
    path.chmod(0o600)
    return path


def test_missing_is_read_only(state):
    assert monitor_status(state) == {'state': 'unavailable'}
    assert recent_events(state) == []
    assert list(state.iterdir()) == []


def test_monitor_whitelists_fields(state):
    report(state, secret='hidden')
    result = monitor_status(state)
    assert result['state'] == 'review_required'
    assert result['dirty'] and not result['stale']
    assert 'secret' not in result


def test_old_report_is_stale(state):
    report(state, checked_at=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat())
    assert monitor_status(state)['stale']


@pytest.mark.parametrize('overrides', [{'head_sha':'bad'}, {'network_requested':True}, {'update_available':False}, {'checked_at':'bad'}])
def test_invalid_report(state, overrides):
    report(state, **overrides)
    assert monitor_status(state) == {'state':'invalid'}


def test_private_files(state):
    path = report(state)
    path.chmod(0o644)
    assert monitor_status(state)['state'] == 'invalid'
    path.unlink()
    path.symlink_to('/etc/passwd')
    assert monitor_status(state)['state'] == 'invalid'


def test_timeline_filters_and_limits(state):
    path = state / 'events.db'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE local_update_events(id INTEGER PRIMARY KEY,timestamp TEXT,actor TEXT,event TEXT,base_sha TEXT,head_sha TEXT)')
        now = datetime.now(timezone.utc)
        for age, event in [(8,'discovered'),(1,'approved'),(0,'deployed'),(0,'unknown')]:
            db.execute('INSERT INTO local_update_events(timestamp,actor,event,base_sha,head_sha) VALUES(?,?,?,?,?)',
                       ((now-timedelta(days=age)).isoformat(),'nexus',event,'a'*40,'b'*40))
    path.chmod(0o600)
    assert [row['event'] for row in recent_events(state)] == ['deployed','approved']
    assert len(recent_events(state,2)) == 1
