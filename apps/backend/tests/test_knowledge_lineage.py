from contextlib import contextmanager
from hashlib import sha256
import json
import sqlite3
from threading import RLock
from uuid import UUID

import pytest
from nexus import knowledge_lineage as k


def ident(i):
    return str(UUID(int=i))


class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.executescript("CREATE TABLE learning_proposals(id TEXT PRIMARY KEY,content TEXT,source TEXT,reviewed_at TEXT,kind TEXT,state TEXT); CREATE TABLE memories(id TEXT PRIMARY KEY,content TEXT,source TEXT); CREATE TABLE memory_metadata(memory_id TEXT PRIMARY KEY,layer TEXT);")
            for sql in k.DDL:
                db.execute(sql)

    def connect(self):
        return sqlite3.connect(self.path)

    def add(self, i, *, record_id="claim", text=None, state="approved", archived=False, mismatch=False, kind="knowledge"):
        uid = ident(i)
        content = json.dumps(dict(schema_version="1.0", id=record_id, title="Fact", text=text or str(i)))
        with self.connect() as db:
            db.execute("INSERT INTO learning_proposals VALUES (?,?,?,?,?,?)", (uid, content, "knowledge-import:v1:jsonl:"+"a"*64, "2026-12-14", kind, state))
            db.execute("INSERT INTO memories VALUES (?,?,?)", (uid, "different" if mismatch else content, "learning:"+uid))
            if archived:
                db.execute("INSERT INTO memory_metadata VALUES (?,?)", (uid, "archived"))
        return sha256(content.encode()).hexdigest()


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.denied = set()
        self.revoke = False

    def require(self, action):
        if action in self.denied:
            raise PermissionError(action)

    @contextmanager
    def authorized_publication(self, epoch, actions):
        with self.lock:
            if self.revoke:
                self.epoch += 1
            if epoch != self.epoch:
                raise PermissionError("revoked")
            for action in actions:
                self.require(action)
            yield


@pytest.fixture
def setup(tmp_path):
    return Store(tmp_path/"db"), Guardian()


def link(setup, a, b, da, db, **kwargs):
    return k.link(*setup, ident(a), ident(b), da, db, "Reviewed", confirmed=kwargs.get("confirmed", True))


def count(store):
    with store.connect() as db:
        return db.execute("SELECT count(*) FROM knowledge_lineage").fetchone()[0]


def test_chain_and_preserve_originals(setup):
    store, g = setup
    a, b, c = [store.add(i) for i in (1, 2, 3)]
    with store.connect() as db:
        before = db.execute("SELECT * FROM memories ORDER BY id").fetchall()
    result = link(setup, 1, 2, a, b)
    assert result["deleted"] is result["retrieval_changed"] is False
    link(setup, 2, 3, b, c)
    middle = k.history(store, g, ident(2))
    assert middle["previous"]["previous_id"] == ident(1)
    assert middle["replacement"]["replacement_id"] == ident(3)
    assert middle["record"]["digest"] == b
    assert k.history(store, g, ident(1))["record"]["digest"] == a
    with store.connect() as db:
        assert db.execute("SELECT * FROM memories ORDER BY id").fetchall() == before


@pytest.mark.parametrize("options", [{"state":"pending"}, {"state":"rejected"}, {"archived":True},
    {"mismatch":True}, {"kind":"feedback"}, {"record_id":"other"}, {"text":"1"}])
def test_invalid_successor(setup, options):
    a = setup[0].add(1)
    b = setup[0].add(2, **options)
    with pytest.raises(ValueError):
        link(setup, 1, 2, a, b)
    assert count(setup[0]) == 0


def test_fork_cycle_merge_and_retry(setup):
    a,b,c,d = [setup[0].add(i) for i in (1,2,3,4)]
    link(setup, 1, 2, a, b)
    link(setup, 3, 4, c, d)
    for old,new,od,nd in [(1,3,a,c),(2,1,b,a),(2,4,b,d),(2,3,b,c),(1,2,a,b)]:
        with pytest.raises(ValueError):
            link(setup, old,new,od,nd)
    assert count(setup[0]) == 2


def test_stale_digest_and_quota(setup, monkeypatch):
    a,b = [setup[0].add(i) for i in (1,2)]
    with pytest.raises(ValueError, match="changed"):
        link(setup, 1, 2, a, "f"*64)
    monkeypatch.setattr(k,"MAX_LINKS",0)
    with pytest.raises(ValueError, match="capacity"):
        link(setup, 1, 2, a, b)
    assert count(setup[0]) == 0


def test_confirmation_denial_and_revocation(setup):
    store,g = setup
    a,b = [store.add(i) for i in (1,2)]
    with pytest.raises(PermissionError):
        link(setup,1,2,a,b,confirmed=1)
    g.denied.add("learning.review")
    with pytest.raises(PermissionError):
        link(setup,1,2,a,b)
    g.denied.clear(); g.revoke=True
    with pytest.raises(PermissionError):
        link(setup,1,2,a,b)
    assert count(store)==0
    g.revoke=False; g.denied.add("memory.read")
    with pytest.raises(PermissionError):
        k.history(store,g,ident(1))


def test_transaction_failure_rolls_back(setup):
    a,b = [setup[0].add(i) for i in (1,2)]
    with setup[0].connect() as db:
        db.execute("CREATE TRIGGER fail AFTER INSERT ON knowledge_lineage BEGIN SELECT RAISE(ABORT,'test'); END")
    with pytest.raises(sqlite3.IntegrityError):
        link(setup,1,2,a,b)
    assert count(setup[0])==0
