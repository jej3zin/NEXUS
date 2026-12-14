from hashlib import sha256
import json
import pytest
from nexus import knowledge_chat_semantic as chat
from nexus.knowledge_global_rank import rank_global
from test_knowledge_chunks import Store, ident

KEY = 'chunks:v1:space'


def prepare(tmp_path):
    store = Store(tmp_path/'db')
    with store.connect() as db:
        db.execute('ALTER TABLE memories ADD COLUMN source TEXT')
        db.execute('CREATE TABLE learning_proposals(id TEXT PRIMARY KEY,content TEXT,source TEXT,kind TEXT,state TEXT,reviewed_at TEXT)')
        for i, kind, state, active, matches, vector in [
            (1,'knowledge','approved',True,True,[0.8,0.6]),
            (2,'knowledge','pending',True,True,[1,0]),
            (3,'knowledge','rejected',True,True,[1,0]),
            (4,'feedback','approved',True,True,[1,0]),
            (5,'knowledge','approved',False,True,[1,0]),
            (6,'knowledge','approved',True,False,[1,0]),
            (7,'knowledge','approved',True,True,[0,1]),
        ]:
            uid = ident(i); content = f'conteudo {i}'
            db.execute('INSERT INTO memories VALUES (?,?,?)',(uid,content,'learning:'+uid))
            db.execute('INSERT INTO learning_proposals VALUES (?,?,?,?,?,?)',
                       (uid,content if matches else 'other','source',kind,state,'2026-12-14'))
            if not active:
                db.execute('INSERT INTO memory_metadata VALUES (?,?)',(uid,'archived'))
            db.execute('INSERT INTO knowledge_chunk_vectors VALUES (?,?,?,?,?)',
                       (KEY,uid,0,sha256(content.encode()).hexdigest(),json.dumps(vector)))
    return store


def test_approval_filter_and_threshold(tmp_path):
    store = prepare(tmp_path)
    ranked = rank_global(store, KEY, [1,0], 8, approved_only=True)
    assert [r['memory_id'] for r in ranked['items']] == [ident(1),ident(7)]
    assert [r['id'] for r in chat.references(store, ranked['items'], 'question')] == [ident(1)]
    assert len(rank_global(store, KEY, [1,0], 8)['items']) == 6


def test_stale_approval_rejected(tmp_path):
    store = prepare(tmp_path)
    ranked = rank_global(store, KEY, [1,0], 8, approved_only=True)
    with store.connect() as db:
        db.execute("UPDATE learning_proposals SET state='rejected' WHERE id=?",(ident(1),))
    assert chat.references(store,ranked['items'],'question') == []


def test_stale_digest_rejected(tmp_path):
    store = prepare(tmp_path)
    ranked = rank_global(store, KEY, [1,0], 8, approved_only=True)
    with store.connect() as db:
        db.execute("UPDATE learning_proposals SET content='changed' WHERE id=?",(ident(1),))
        db.execute("UPDATE memories SET content='changed' WHERE id=?",(ident(1),))
    assert chat.references(store,ranked['items'],'question') == []


def test_merge_preserves_lexical_and_deduplicates():
    a,b,c = ({'id':str(i)} for i in range(3))
    assert chat.combine([a],[a,b,c]) == [a,b]
    assert chat.combine([a,b],[c]) == [a,b]
    assert chat.combine([],[]) == []


def test_retrieve_uses_single_query_and_review_scope(tmp_path, monkeypatch):
    import asyncio
    import sys
    from types import SimpleNamespace
    from test_knowledge_chunks import Guardian
    store = prepare(tmp_path)
    guardian = Guardian()
    calls = []
    async def run(g, store, catalog, provider, name, digest, context, confirmed, operation, **kwargs):
        assert confirmed is True
        assert kwargs == {"expected_epoch": 0, "chat_preparation": True, "extra_actions": ("learning.read",)}
        async def vector(text):
            calls.append(text)
            return [1,0]
        async def admit():
            pass
        return await operation(vector, lambda d:'space', g.check, admit)
    monkeypatch.setitem(sys.modules,'nexus.routed_memory_vectors',SimpleNamespace(run=run))
    rows = asyncio.run(chat.retrieve(guardian, store, None, None, 'model', 'digest',4096,'question',0))
    assert calls == ['question']
    assert [row['id'] for row in rows] == [ident(1)]
