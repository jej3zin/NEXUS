import asyncio
from hashlib import sha256
import json

import pytest

from nexus import knowledge_global_rank as rank, knowledge_chunk_service as service
from test_knowledge_chunks import Store, Guardian, seed, ident

KEY = 'chunks:v1:space'


def put(store, i, content='short', vector=(0, 1), part=0, digest=None, key=KEY):
    with store.connect() as db:
        db.execute('INSERT INTO knowledge_chunk_vectors VALUES (?,?,?,?,?)',
                   (key, ident(i), part, digest or sha256(content.encode()).hexdigest(), json.dumps(list(vector))))


def test_best_beyond_first_page(tmp_path):
    store = Store(tmp_path / 'db')
    seed(store, 140)
    for i in range(1, 141):
        put(store, i, vector=(1, 0) if i == 140 else (0, 1))
    result = rank.rank_global(store, KEY, [1, 0], 3)
    assert [r['memory_id'] for r in result['items']] == [ident(140), ident(1), ident(2)]
    assert result['scanned_chunks'] == result['valid_chunks'] == result['matched_memories'] == 140
    assert result['ranking_scope'] == 'indexed_snapshot' and not result['library_complete']


def test_one_best_chunk_per_memory(tmp_path):
    store = Store(tmp_path / 'db')
    content = 'A'*1200+'Z'*1200
    seed(store, 2, content)
    put(store, 1, content, (1, 0), part=0)
    put(store, 1, content, (1, 0), part=1)
    put(store, 2, content, (1, 1), part=1)
    result = rank.rank_global(store, KEY, [1, 0], 2)
    assert [(r['memory_id'], r['part']) for r in result['items']] == [(ident(1), 0), (ident(2), 1)]
    assert 'Z' in result['items'][1]['text']
    assert result['valid_chunks'] == 3 and result['matched_memories'] == 2


def test_stale_corrupt_archived_and_other_space(tmp_path):
    store = Store(tmp_path / 'db')
    seed(store, 5)
    put(store, 1, digest='stale')
    put(store, 2, vector=(0, 0))
    put(store, 3)
    put(store, 4, key='other')
    put(store, 5, vector=(1, 0))
    with store.connect() as db:
        db.execute('INSERT INTO memory_metadata VALUES (?,?)', (ident(3), 'archived'))
    # Inject a stale archived cache entry to verify the read-side filter as well.
    put(store, 3)
    result = rank.rank_global(store, KEY, [1, 0], 10)
    assert result['scanned_chunks'] == 3 and result['valid_chunks'] == 1
    assert [r['memory_id'] for r in result['items']] == [ident(5)]


def test_quota_and_timeout_fail_closed(tmp_path, monkeypatch):
    store = Store(tmp_path / 'db')
    seed(store, 2)
    put(store, 1)
    put(store, 2)
    monkeypatch.setattr(rank, 'MAX_CHUNKS', 1)
    with pytest.raises(ValueError, match='quota'):
        rank.rank_global(store, KEY, [1, 0], 1)
    monkeypatch.setattr(rank, 'TIMEOUT', 0)
    with pytest.raises(TimeoutError):
        rank.rank_global(store, KEY, [1, 0], 1)


def test_cancellation_and_empty_cache(tmp_path):
    store = Store(tmp_path / 'db')
    assert rank.rank_global(store, KEY, [1, 0], 1)['items'] == []
    with pytest.raises(TimeoutError):
        rank.rank_global(store, KEY, [1, 0], 1, cancelled=lambda: True)


@pytest.mark.parametrize('limit', [0, 51, True])
def test_invalid_limit(tmp_path, limit):
    with pytest.raises(ValueError):
        rank.rank_global(Store(tmp_path / 'db'), KEY, [1, 0], limit)


def test_routed_global_search(tmp_path, monkeypatch):
    store = Store(tmp_path / 'db')
    guardian = Guardian()
    seed(store, 1)
    put(store, 1, vector=(1, 0))
    async def route(g, store, catalog, provider, name, model_digest, context,
                    confirmed, operation, write=False, **kwargs):
        assert confirmed is True and write is False
        async def vector(text):
            assert text == 'question'
            return [1, 0]
        async def admit():
            pass
        return await operation(vector, lambda d: 'space', guardian.check, admit)
    monkeypatch.setattr(service, '_route', route)
    result = asyncio.run(service.search_global(guardian, store, None, None, 'model', 'digest', 4096,
                                               'question', 1, True))
    assert result['items'][0]['memory_id'] == ident(1) and result['space'] == KEY


def test_revoked_global_search(tmp_path, monkeypatch):
    store = Store(tmp_path / 'db')
    guardian = Guardian()
    async def route(g, store, catalog, provider, name, model_digest, context,
                    confirmed, operation, write=False, **kwargs):
        async def vector(text):
            guardian.epoch += 1
            return [1, 0]
        async def admit():
            pass
        return await operation(vector, lambda d: 'space', guardian.check, admit)
    monkeypatch.setattr(service, '_route', route)
    with pytest.raises(PermissionError):
        asyncio.run(service.search_global(guardian, store, None, None, 'model', 'digest', 4096,
                                           'question', 1, True))
