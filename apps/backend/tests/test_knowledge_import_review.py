import json
import sqlite3
from datetime import datetime, timezone

import pytest
from nexus import knowledge_import_review as r

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.executescript('''CREATE TABLE learning_proposals(id TEXT PRIMARY KEY,content TEXT,source TEXT,reviewed_at TEXT,kind TEXT,state TEXT);
                CREATE TABLE memories(id TEXT PRIMARY KEY,content TEXT,source TEXT);
                CREATE TABLE memory_metadata(memory_id TEXT PRIMARY KEY,layer TEXT);''')

    def connect(self):
        return sqlite3.connect(self.path)

    def add(self, ident, *, state='approved', kind='knowledge', archived=False, mismatch=False,
            reviewed='2026-12-05T00:00:00+00:00', source=None, raw=None, **fields):
        data = dict(schema_version='1.0', id='claim', title='Title', text='Fact', event_date='2024',
                    date_precision='year', source_urls=['https://example.org/fact'], status='histórico')
        data.update(fields)
        content = json.dumps(data, ensure_ascii=False) if raw is None else raw
        source = source or 'knowledge-import:v1:jsonl:'+'a'*64
        with self.connect() as db:
            db.execute('INSERT INTO learning_proposals VALUES (?,?,?,?,?,?)',(ident,content,source,reviewed,kind,state))
            db.execute('INSERT INTO memories VALUES (?,?,?)',(ident,'different' if mismatch else content,'learning:'+ident))
            if archived:
                db.execute('INSERT INTO memory_metadata VALUES (?,?)',(ident,'archived'))


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path/'db')


def audit(store, **kwargs):
    return r.audit(store, now=NOW, **kwargs)


def test_scope_and_unchanged_database(store):
    store.add('a')
    store.add('b', state='pending')
    store.add('c', state='rejected')
    store.add('d', archived=True)
    store.add('e', mismatch=True)
    store.add('f', kind='feedback')
    store.add('g', source='user')
    before = store.path.read_bytes()
    report = audit(store)
    assert report['scanned'] == report['structured'] == 1
    assert report['priority_count'] == report['variant_group_count'] == 0
    assert store.path.read_bytes() == before
    assert report['verified'] is report['network_used'] is False


def test_variant_across_more_than_one_review_page(store):
    store.add('000', text='first')
    for i in range(1, 60):
        store.add(f'{i:03}', id=f'other-{i}')
    store.add('060', text='revised', source='knowledge-import:v1:json:'+'b'*64)
    result = audit(store, limit=1)
    assert result['scanned'] == 61 and result['variant_group_count'] == 1
    assert result['variant_groups'][0]['record_ids'] == ['000','060']
    assert result['variant_groups'][0]['status'] == 'compare_manually'


def test_source_only_changes_not_variant(store):
    store.add('a')
    store.add('b', source_urls=['https://different.example/claim'])
    assert audit(store)['variant_group_count'] == 0


@pytest.mark.parametrize('status,due', [('histórico', False), ('revisável', False), ('provisório', True), ('em_evolução', True)])
def test_status_based_review_interval(store, status, due):
    store.add('a', status=status)
    assert audit(store)['reason_counts']['review_due'] == int(due)


def test_missing_fields_unknown_date_generic(store):
    store.add('a', reviewed='not-a-date', source_urls=[], event_date='bad', status='unknown')
    store.add('b', raw='generic text')
    report = audit(store)
    assert report['scanned'] == 2 and report['generic'] == 1
    assert report['priority_count'] == 1
    assert set(report['priorities'][0]['reasons']) == {'unknown_review_date','missing_reported_source','missing_reported_event_date','unknown_reported_status'}


def test_limit_priorities(store):
    for i in range(3):
        store.add(str(i), reviewed='2024-01-01T00:00:00+00:00', id=str(i))
    report = audit(store, limit=1)
    assert report['priority_count'] == 3 and len(report['priorities']) == 1


def test_quota_does_not_publish_partial_global_report(store, monkeypatch):
    store.add('a'); store.add('b')
    monkeypatch.setattr(r, 'MAX_RECORDS', 1)
    with pytest.raises(ValueError, match='snapshot limit'):
        audit(store)


@pytest.mark.parametrize('limit', [0,51,True])
def test_invalid_limit(store, limit):
    with pytest.raises(ValueError):
        audit(store, limit=limit)
