from contextlib import contextmanager
import sqlite3
from threading import RLock

import pytest
from nexus import knowledge_embedding_settings as s


class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            for sql in s.DDL:
                db.execute(sql)

    def connect(self):
        return sqlite3.connect(self.path)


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


VALUE = dict(provider="ollama", model="nomic-embed-text:latest", digest="a"*64, context_tokens=4096)


@pytest.fixture
def setup(tmp_path):
    return Store(tmp_path/"db"), Guardian()


def test_persistence_and_no_implicit_authority(setup):
    store, g = setup
    assert s.read(store, g) == {"revision": 0, "preference": None}
    saved = s.save(store, g, dict(VALUE, digest="sha256:"+"a"*64), 0, True)
    assert saved == {"revision": 1, "preference": VALUE}
    reopened = Store(store.path)
    assert s.read(reopened, g) == saved
    with pytest.raises(PermissionError):
        s.resolve(reopened, g, 1, False)
    assert s.resolve(reopened, g, 1, True) == VALUE
    assert "confirmed" not in saved["preference"]


def test_clear_and_revision_tombstone(setup):
    store, g = setup
    s.save(store, g, VALUE, 0, True)
    assert s.save(store, g, None, 1, True) == {"revision": 2, "preference": None}
    with pytest.raises(ValueError):
        s.resolve(store, g, 1, True)
    with pytest.raises(ValueError):
        s.save(store, g, VALUE, 0, True)
    assert s.save(store, g, VALUE, 2, True)["revision"] == 3


@pytest.mark.parametrize("change", [{"provider":"cloud"},{"model":"x:cloud"},{"model":"https://example.org"},
    {"digest":"invalid"},{"context_tokens":True},{"context_tokens":0},{"confirmed":True}])
def test_invalid_preference(setup, change):
    store, g = setup
    with pytest.raises(ValueError):
        s.save(store, g, dict(VALUE, **change), 0, True)
    assert s.read(store, g)["revision"] == 0


def test_denied_and_revoked(setup):
    store, g = setup
    g.denied.add("models.configure")
    with pytest.raises(PermissionError):
        s.save(store, g, VALUE, 0, True)
    g.denied.clear()
    g.revoke = True
    with pytest.raises(PermissionError):
        s.save(store, g, VALUE, 0, True)
    g.revoke = False
    assert s.read(store, g)["revision"] == 0
    g.denied.add("models.read")
    with pytest.raises(PermissionError):
        s.read(store, g)


def test_stale_update_and_failed_write_rollback(setup):
    store, g = setup
    s.save(store, g, VALUE, 0, True)
    with pytest.raises(ValueError):
        s.save(store, g, None, 0, True)
    with store.connect() as db:
        db.execute("CREATE TRIGGER fail BEFORE UPDATE ON knowledge_embedding_settings BEGIN SELECT RAISE(ABORT,'test'); END")
    with pytest.raises(sqlite3.IntegrityError):
        s.save(store, g, None, 1, True)
    assert s.read(store, g) == {"revision": 1, "preference": VALUE}


@pytest.mark.parametrize("confirmed", [False, 1, "true"])
def test_explicit_confirmation(setup, confirmed):
    with pytest.raises(PermissionError):
        s.save(*setup, VALUE, 0, confirmed)
