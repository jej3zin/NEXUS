from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from nexus.selfdev_startup_timeline import startup_timeline, combine_events

NOW = datetime(2026, 11, 30, 21, tzinfo=timezone.utc)


def report(ended=NOW, **kwargs):
    return dict(session=str(uuid4()), revision='a'*40, state='incomplete',
                started=(ended-timedelta(seconds=1)).isoformat(), ended=ended.isoformat(),
                checks={'integrity':'unavailable'}, output='private', **kwargs)


def test_no_service_vs_empty():
    assert startup_timeline(None, now=NOW) == ({'available':False,'reports':[]}, [])
    assert startup_timeline([], now=NOW) == ({'available':True,'reports':[]}, [])


def test_window_and_projection():
    valid = report(NOW-timedelta(days=7))
    latest = report(NOW.astimezone(timezone(timedelta(hours=-3))))
    state, events = startup_timeline([valid, latest, report(NOW+timedelta(seconds=1)),
                                      report(NOW-timedelta(days=8))], now=NOW)
    assert state['available'] and len(state['reports']) == 2
    assert [row['id'] for row in events] == ['selfdev:'+latest['session'], 'selfdev:'+valid['session']]
    assert all(row['category'] == 'selfdev' and row['source']=='a'*40 for row in events)
    assert 'private' not in str(state) and 'private' not in str(events)


def test_invalid_report_fails_closed():
    row = report()
    row['state'] = 'passed'
    assert startup_timeline([row], now=NOW) == ({'available':False,'reports':[]}, [])


def test_merge_bounds_and_real_instant():
    _, events = startup_timeline([report()], now=NOW)
    local = dict(id='memory:1', timestamp=(NOW-timedelta(minutes=1)).astimezone(timezone(timedelta(hours=5))).isoformat())
    assert combine_events([local], events, 1) == events
    assert combine_events([local], events+events, 2) == [*events,local]


@pytest.mark.parametrize('limit',[0,501,True])
def test_invalid_limit(limit):
    with pytest.raises(ValueError):
        combine_events([], [], limit)
