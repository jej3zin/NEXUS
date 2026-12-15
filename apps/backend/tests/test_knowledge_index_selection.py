from contextlib import contextmanager, closing
import sqlite3
from threading import RLock

import pytest
from nexus import knowledge_embedding_settings as settings, knowledge_index_selection as selection


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.denied = set()

    def require(self, action):
        if action in self.denied:
            raise PermissionError(action)

    @contextmanager
    def authorized_publication(self, epoch, actions):
        with self.lock:
            if epoch != self.epoch:
                raise PermissionError("revoked")
            for action in actions:
                self.require(action)
            yield


class Store:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db, db:
            for sql in settings.DDL:
                db.execute(sql)

    def connect(self):
        return sqlite3.connect(self.path)


PREFERENCE = dict(provider="ollama", model="nomic-embed-text:latest", digest="a"*64, context_tokens=4096)


@pytest.fixture
def setup(tmp_path):
    store, g = Store(tmp_path/"db"), Guardian()
    settings.save(store, g, PREFERENCE, 0, True)
    return store, g


def test_exact_revision_and_scope(setup):
    store, g = setup
    config = selection.prepare(store, g, 1, 768, "chunks", True)
    assert config == {**PREFERENCE, "dimensions": 768, "scope": "chunks", "preference_revision": 1}
    selection.verify(store, g, config)
    selection.verify(store, g, {"model": "legacy"})


@pytest.mark.parametrize("revision,dimensions,scope,confirmed,error", [(0,768,"chunks",True,ValueError),
    (2,768,"chunks",True,ValueError), (1,0,"chunks",True,ValueError), (1,True,"chunks",True,ValueError),
    (1,2049,"chunks",True,ValueError), (1,768,"other",True,ValueError), (1,768,"chunks",False,PermissionError)])
def test_invalid_selection(setup,revision,dimensions,scope,confirmed,error):
    with pytest.raises(error):
        selection.prepare(*setup,revision,dimensions,scope,confirmed)


def test_changed_removed_and_denied_preferences(setup):
    store,g=setup
    config=selection.prepare(store,g,1,768,"chunks",True)
    with pytest.raises(PermissionError):
        selection.verify(store,g,{**config,"digest":"b"*64})
    g.denied.add("models.read")
    with pytest.raises(PermissionError):
        selection.verify(store,g,config)
    g.denied.clear()
    settings.save(store,g,PREFERENCE,1,True)
    with pytest.raises(PermissionError):
        selection.verify(store,g,config)
    config=selection.prepare(store,g,2,768,"chunks",True)
    settings.save(store,g,None,2,True)
    with pytest.raises(PermissionError):
        selection.verify(store,g,config)
