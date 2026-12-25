import asyncio
from contextlib import contextmanager
import sqlite3
from threading import RLock
from uuid import UUID

import pytest
from nexus import knowledge_chunks as k


class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.execute('CREATE TABLE memories(id TEXT PRIMARY KEY, content TEXT)')
            db.execute('CREATE TABLE memory_metadata(memory_id TEXT PRIMARY KEY, layer TEXT)')
            for sql in k.DDL:
                db.execute(sql)

    def connect(self):
        return sqlite3.connect(self.path)


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0

    def check(self):
        pass

    @contextmanager
    def authorized_publication(self, epoch, actions):
        if epoch != self.epoch:
            raise PermissionError('revoked')
        yield


def ident(i):
    return str(UUID(int=i))


@pytest.fixture
def setup(tmp_path):
    return Store(tmp_path/'db'), Guardian(), []


def seed(store, n, text='short'):
    with store.connect() as db:
        db.executemany('INSERT INTO memories VALUES (?,?)', [(ident(i+1), text) for i in range(n)])


def refresh(setup, **kwargs):
    store, g, calls = setup
    async def vector(text):
        calls.append(text)
        return [1, 0]
    async def admit():
        pass
    return asyncio.run(k.refresh_page(g, store, kwargs.pop('vector', vector), lambda d:'space',
                                      g.check, kwargs.pop('admit', admit), dimensions=2, **kwargs))


def count(store):
    with store.connect() as db:
        return db.execute('SELECT count(*) FROM knowledge_chunk_vectors').fetchone()[0]


def test_full_content():
    text = 'a'*15999+'Z'
    parts = k.chunks(text)
    assert parts[0]+''.join(p[k.OVERLAP:] for p in parts[1:]) == text
    assert all(len(p)<=k.CHARS for p in parts)
    assert parts[-1].endswith('Z')


def test_resume_large_memory(setup):
    seed(setup[0], 1, 'a'*15999+'Z')
    cursor = ''
    for _ in range(20):
        result = refresh(setup, cursor=cursor, batch_size=2)
        if result['done']:
            break
        cursor = result['next_cursor']
    assert result['done']
    assert len(setup[2]) == len(k.chunks('a'*15999+'Z')) == count(setup[0])
    assert refresh(setup)['processed'] == 0


def test_more_than_64_memories(setup):
    seed(setup[0], 80)
    cursor = ''
    for _ in range(20):
        result = refresh(setup, cursor=cursor, batch_size=8)
        if result['done']:
            break
        cursor = result['next_cursor']
    assert result['done'] and count(setup[0]) == 80
    assert len(setup[2]) == 80


def test_archive_and_edit_invalidate(setup):
    store = setup[0]
    seed(store, 2)
    refresh(setup)
    with store.connect() as db:
        db.execute('UPDATE memories SET content=? WHERE id=?', ('new', ident(1)))
        db.execute('INSERT INTO memory_metadata VALUES (?,?)', (ident(2), 'archived'))
    assert count(store) == 0
    refresh(setup)
    assert count(store) == 1
    with store.connect() as db:
        db.execute('DELETE FROM memories WHERE id=?', (ident(1),))
    assert count(store) == 0


def test_revocation_no_publication(setup):
    seed(setup[0], 1)
    async def revoke():
        setup[1].epoch += 1
    with pytest.raises(PermissionError):
        refresh(setup, admit=revoke)
    assert count(setup[0]) == 0


def test_concurrent_edit(setup):
    seed(setup[0], 1)
    async def edit(text):
        with setup[0].connect() as db:
            db.execute('UPDATE memories SET content=?', ('new',))
        return [1,0]
    with pytest.raises(ValueError, match='changed'):
        refresh(setup, vector=edit)
    assert count(setup[0]) == 0


def test_quota_rolls_back(setup, monkeypatch):
    seed(setup[0], 2)
    monkeypatch.setattr(k, 'MAX_CHUNKS', 1)
    with pytest.raises(ValueError, match='quota'):
        refresh(setup)
    assert count(setup[0]) == 0


def test_rank_page(setup, monkeypatch):
    seed(setup[0], 3)
    refresh(setup)
    monkeypatch.setattr(k, 'SCAN', 2)
    with setup[0].connect() as db:
        first = k.rank_page(db, 'chunks:v1:space', [1,0])
        assert len(first['items']) == 2 and first['partial']
        second = k.rank_page(db, 'chunks:v1:space', [1,0], after_id=first['next_cursor'][0], after_part=first['next_cursor'][1])
        assert len(second['items']) == 1 and not second['partial']
        assert second['items'][0]['memory_id'] == ident(3)


@pytest.mark.parametrize('kwargs',[{'cursor':'bad'},{'batch_size':0},{'batch_size':9}])
def test_invalid_input(setup, kwargs):
    with pytest.raises(ValueError):
        refresh(setup, **kwargs)
