import asyncio
from contextlib import closing, contextmanager
import sqlite3
from threading import Lock, RLock
from types import SimpleNamespace
from uuid import UUID

import pytest
from nexus import knowledge_chunks as k


@pytest.fixture
def state(tmp_path):
    path = tmp_path / 'state.db'
    def connect():
        return sqlite3.connect(path)
    with closing(connect()) as db, db:
        db.execute('CREATE TABLE memories(id TEXT PRIMARY KEY, content TEXT NOT NULL)')
        db.execute('CREATE TABLE memory_metadata(memory_id TEXT PRIMARY KEY, layer TEXT)')
        for sql in k.DDL:
            db.execute(sql)
    class Guardian:
        lock = RLock()
        control = Lock()
        epoch = 0
        @contextmanager
        def authorized_publication(self, epoch, actions):
            with self.lock, self.control:
                if epoch != self.epoch:
                    raise PermissionError('revoked')
                yield
    return SimpleNamespace(connect=connect), Guardian()


def ident(n):
    return str(UUID(int=n))


def run(state, *, cursor='', batch_size=1, vector=None):
    store, g = state
    async def default(text):
        return [1, 0]
    async def admit():
        pass
    return asyncio.run(k.refresh_page(g, store, vector or default, lambda _: 'test', lambda: None,
                                      admit, dimensions=2, cursor=cursor, batch_size=batch_size))


def seed(state, rows):
    with closing(state[0].connect()) as db, db:
        db.executemany('INSERT INTO memories VALUES (?,?)', rows)


def read(state, table):
    with closing(state[0].connect()) as db:
        return db.execute('SELECT * FROM ' + table + ' ORDER BY 1,2').fetchall()


def test_invalid_text_does_not_block_valid_memory(state):
    rows = [(ident(1), ' \t\n'), (ident(2), 'x'*16001), (ident(3), 'valid')]
    seed(state, rows)
    result = run(state)
    assert result['done'] and result['completed_memories'] == 1
    assert result['skipped_memories'] == 2 and result['processed'] == 1
    assert read(state, 'memories') == rows
    assert [r[1] for r in read(state, 'knowledge_chunk_vectors')] == [ident(3)]


def test_invalid_identifiers_do_not_break_cursor(state, monkeypatch):
    monkeypatch.setattr(k, 'PAGE', 1)
    seed(state, [('!legacy', 'invalid id'), (ident(1), 'one'), (ident(2), 'two'), ('z'*100, 'invalid id')])
    first = run(state)
    assert not first['done'] and first['next_cursor'] == ident(1)
    second = run(state, cursor=first['next_cursor'])
    assert second['done'] and second['completed_memories'] == 1
    assert [r[1] for r in read(state, 'knowledge_chunk_vectors')] == [ident(1), ident(2)]
    assert len(read(state, 'memories')) == 4


def test_only_skipped_page_advances(state, monkeypatch):
    monkeypatch.setattr(k, 'PAGE', 2)
    seed(state, [(ident(1), ' '), (ident(2), '\t'), (ident(3), 'valid')])
    first = run(state)
    assert first['skipped_memories'] == 2 and first['completed_memories'] == 0
    assert not first['done'] and first['next_cursor'] == ident(2)
    assert run(state, cursor=first['next_cursor'])['done']


def test_skip_removes_stale_cache_but_not_other_spaces(state):
    seed(state, [(ident(1), ' '), (ident(2), 'valid')])
    with closing(state[0].connect()) as db, db:
        db.executemany('INSERT INTO knowledge_chunk_vectors VALUES (?,?,?,?,?)',
                       [('chunks:v1:test', ident(1), 0, 'old', '[1,0]'),
                        ('other', ident(1), 0, 'old', '[1,0]')])
    assert run(state)['skipped_memories'] == 1
    assert [(r[0], r[1]) for r in read(state, 'knowledge_chunk_vectors')] == [
        ('chunks:v1:test', ident(2)), ('other', ident(1))]


def test_provider_error_is_not_treated_as_invalid_memory(state):
    seed(state, [(ident(1), 'valid')])
    async def fail(text):
        raise ValueError('provider unavailable')
    with pytest.raises(ValueError, match='provider unavailable'):
        run(state, vector=fail)
    assert not read(state, 'knowledge_chunk_vectors')
