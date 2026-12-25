from contextlib import closing
from hashlib import sha256
import sqlite3
from types import SimpleNamespace
from uuid import UUID

import pytest
from nexus import knowledge_chunks as chunks, knowledge_global_rank as ranking

KEY = 'chunks:v1:test'


def ident(n):
    return str(UUID(int=n))


@pytest.fixture
def store(tmp_path):
    path = tmp_path / 'state.db'
    def connect():
        return sqlite3.connect(path)
    with closing(connect()) as db, db:
        db.execute('CREATE TABLE memories(id TEXT PRIMARY KEY, content TEXT NOT NULL)')
        db.execute('CREATE TABLE memory_metadata(memory_id TEXT PRIMARY KEY, layer TEXT)')
        for sql in chunks.DDL:
            db.execute(sql)
    return SimpleNamespace(connect=connect)


def put(store, key, content='valid', part=0, raw='[1,0]'):
    digest = sha256(content.encode() if isinstance(content, str) else content).hexdigest()
    with closing(store.connect()) as db, db:
        db.execute('INSERT INTO memories VALUES (?,?)', (key, content))
        db.execute('INSERT INTO knowledge_chunk_vectors VALUES (?,?,?,?,?)', (KEY, key, part, digest, raw))


def page(store, **kwargs):
    with closing(store.connect()) as db:
        return chunks.rank_page(db, KEY, [1,0], **kwargs)


def global_rank(store):
    return ranking.rank_global(store, KEY, [1,0], 10)


def test_legacy_id_never_becomes_page_cursor(store, monkeypatch):
    monkeypatch.setattr(chunks, 'SCAN', 1)
    put(store, '!legacy')
    put(store, ident(1))
    put(store, ident(2))
    first = page(store)
    assert first['next_cursor'] == [ident(1), 0]
    second = page(store, after_id=first['next_cursor'][0], after_part=first['next_cursor'][1])
    assert not second['partial'] and second['items'][0]['memory_id'] == ident(2)
    assert [x['memory_id'] for x in global_rank(store)['items']] == [ident(1), ident(2)]


def test_invalid_part_never_becomes_page_cursor(store, monkeypatch):
    monkeypatch.setattr(chunks, 'SCAN', 1)
    put(store, ident(1), part=0.5)
    put(store, ident(2), part=16)
    put(store, ident(3), part=0)
    put(store, ident(4), part=0)
    first = page(store)
    assert first['next_cursor'] == [ident(3), 0]
    assert page(store, after_id=ident(3), after_part=0)['items'][0]['memory_id'] == ident(4)
    assert [x['memory_id'] for x in global_rank(store)['items']] == [ident(3), ident(4)]


@pytest.mark.parametrize('rank', [page, global_rank])
def test_corrupt_content_and_oversized_vectors_are_not_ranked(store, rank, monkeypatch):
    put(store, ident(1), b'legacy bytes')
    put(store, ident(2), 'x'*16001)
    put(store, ident(3), raw=' '*65536+'[1,0]')
    put(store, ident(4), raw=b'[1,0]')
    put(store, ident(5), 'válido 🧠')
    import json
    original = json.loads
    seen = []
    def bounded(value, *args, **kwargs):
        assert isinstance(value, str) and len(value.encode('utf-8')) <= 65536
        seen.append(value)
        return original(value, *args, **kwargs)
    monkeypatch.setattr(json, 'loads', bounded)
    result = rank(store)
    assert [x['memory_id'] for x in result['items']] == [ident(5)]
    assert seen == ['[1,0]']


def test_no_canonical_or_cache_writes(store):
    put(store, '!legacy')
    put(store, ident(1))
    with closing(store.connect()) as db:
        before = list(db.iterdump())
    page(store)
    global_rank(store)
    with closing(store.connect()) as db:
        assert list(db.iterdump()) == before


@pytest.mark.parametrize('rank', [page, global_rank])
def test_deeply_nested_invalid_vector_does_not_abort_search(store, rank):
    put(store, ident(1), raw='['*2000+'0'+']'*2000)
    put(store, ident(2))
    assert [x['memory_id'] for x in rank(store)['items']] == [ident(2)]


def test_approved_only_preserves_canonical_provenance(store):
    for i in range(1, 6):
        put(store, ident(i))
    put(store, '!legacy')
    with closing(store.connect()) as db, db:
        db.execute('ALTER TABLE memories ADD COLUMN source TEXT')
        db.execute("UPDATE memories SET source='learning:'||id")
        db.execute('CREATE TABLE learning_proposals(id TEXT PRIMARY KEY, kind TEXT, state TEXT, reviewed_at TEXT, content TEXT)')
        db.executemany('INSERT INTO learning_proposals VALUES (?,?,?,?,?)', [
            (ident(1), 'knowledge', 'approved', 'time', 'valid'),
            (ident(2), 'knowledge', 'pending', None, 'valid'),
            (ident(3), 'knowledge', 'approved', 'time', 'changed'),
            (ident(4), 'knowledge', 'approved', 'time', 'valid'),
            (ident(5), 'skill', 'approved', 'time', 'valid'),
            ('!legacy', 'knowledge', 'approved', 'time', 'valid'),
        ])
        db.execute("INSERT INTO memory_metadata VALUES (?, 'archived')", (ident(4),))
    result = ranking.rank_global(store, KEY, [1,0], 10, approved_only=True)
    assert [x['memory_id'] for x in result['items']] == [ident(1)]
    assert result['items'][0]['content_digest'] == sha256(b'valid').hexdigest()
    assert result['verified'] is False and result['library_complete'] is False
