import asyncio
from contextlib import contextmanager
from hashlib import sha256
import json
import math
import sqlite3
from threading import RLock

import pytest

from nexus.knowledge_index import refresh_window


class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.executescript("""CREATE TABLE memories(id TEXT PRIMARY KEY, content TEXT, active INTEGER);
                CREATE TABLE routed_memory_vectors(space TEXT,memory_id TEXT,digest TEXT,vector TEXT,
                PRIMARY KEY(space,memory_id));""")
            db.executemany("INSERT INTO memories VALUES (?,?,1)", [(str(i), f"content {i}") for i in range(5)])

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.denied = False

    def check(self):
        if self.denied:
            raise PermissionError("revoked")

    @contextmanager
    def authorized_publication(self, epoch, actions):
        assert "memory.write" in actions and "models.embed" in actions
        with self.lock:
            self.check()
            if self.epoch != epoch:
                raise PermissionError("revoked")
            yield


def snapshot(store, db):
    return [dict(row) for row in db.execute("SELECT id,content FROM memories WHERE active=1 ORDER BY id LIMIT 4")]


def normalize(value):
    if not isinstance(value, list) or not value or not all(type(v) in (int, float) and math.isfinite(v) for v in value):
        raise ValueError("invalid vector")
    norm = math.hypot(*value)
    if not norm:
        raise ValueError("zero vector")
    return [v / norm for v in value]


@pytest.fixture
def setup(tmp_path):
    return Store(tmp_path / "db"), Guardian(), []


def cache(store, key="space:2"):
    with store.connect() as db:
        return {r[0]: (r[1], r[2]) for r in db.execute("SELECT memory_id,digest,vector FROM routed_memory_vectors WHERE space=?", (key,))}


def put(store, key, ident, content, vector="[1,0]"):
    with store.connect() as db:
        db.execute("INSERT INTO routed_memory_vectors VALUES (?,?,?,?)", (key, ident, sha256(content.encode()).hexdigest(), vector))


def refresh(setup, **kwargs):
    store, guardian, calls = setup
    async def vector(text):
        calls.append(text)
        return [1, 0]
    async def admit():
        pass
    params = dict(snapshot=snapshot, normalize=normalize, dimensions=2, batch_size=2,
                  window=4, prefix=4000, max_spaces=4)
    params.update(kwargs)
    return asyncio.run(refresh_window(guardian, store, params.pop("vector", vector), lambda d: f"space:{d}",
                                      guardian.check, params.pop("admit", admit), **params))


def test_incremental_resume_and_reuse(setup):
    store, _, calls = setup
    put(store, "other", "0", "content 0")
    a = refresh(setup)
    assert (a["processed"], a["remaining"], a["reused"]) == (2, 2, 0)
    b = refresh(setup)
    assert (b["processed"], b["remaining"], b["reused"]) == (2, 0, 2)
    c = refresh(setup)
    assert (c["processed"], c["remaining"], c["reused"]) == (0, 0, 4)
    assert calls == [f"content {i}" for i in range(4)]
    assert set(cache(store)) == {"0", "1", "2", "3"}
    assert set(cache(store, "other")) == {"0"}


def test_stale_corrupt_and_outside_window(setup):
    store, _, calls = setup
    put(store, "space:2", "0", "old")
    put(store, "space:2", "1", "content 1", "broken")
    put(store, "space:2", "2", "content 2")
    put(store, "space:2", "4", "content 4")
    result = refresh(setup)
    assert (result["reused"], result["removed"], result["remaining"]) == (1, 3, 1)
    assert calls == ["content 0", "content 1"]
    assert set(cache(store)) == {"0", "1", "2"}


def test_dimension_failure_preserves_cache(setup):
    store, _, _ = setup
    put(store, "space:2", "0", "content 0")
    before = cache(store)
    async def wrong(text):
        return [1, 0, 0]
    with pytest.raises(ValueError, match="dimensions"):
        refresh(setup, vector=wrong)
    assert cache(store) == before


def test_memory_change_rejects_publication(setup):
    store, _, _ = setup
    async def changed(text):
        with store.connect() as db:
            db.execute("UPDATE memories SET content='new' WHERE id='0'")
        return [1, 0]
    with pytest.raises(ValueError, match="changed"):
        refresh(setup, vector=changed)
    assert cache(store) == {}


def test_concurrent_cache_change_rejects_publication(setup):
    store, _, _ = setup
    async def changed():
        put(store, "space:2", "0", "content 0")
    with pytest.raises(ValueError, match="changed"):
        refresh(setup, admit=changed)
    assert set(cache(store)) == {"0"}


def test_revocation_preserves_cache(setup):
    store, guardian, _ = setup
    async def revoke():
        guardian.epoch += 1
    with pytest.raises(PermissionError):
        refresh(setup, admit=revoke)
    assert cache(store) == {}


def test_space_limit(setup):
    store, _, _ = setup
    for i in range(4):
        put(store, f"other:{i}", "0", "content 0")
    with pytest.raises(ValueError, match="space limit"):
        refresh(setup)
    assert cache(store) == {}


def test_archive_prunes_cache(setup):
    store, _, _ = setup
    refresh(setup)
    with store.connect() as db:
        db.execute("UPDATE memories SET active=0 WHERE id='0'")
    assert refresh(setup)["removed"] == 1
    assert "0" not in cache(store)


@pytest.mark.parametrize("kwargs", [{"dimensions": 0}, {"dimensions": 2049}, {"dimensions": True}, {"batch_size": 9}, {"batch_size": 0}])
def test_limits(setup, kwargs):
    with pytest.raises(ValueError):
        refresh(setup, **kwargs)
    assert cache(setup[0]) == {}
