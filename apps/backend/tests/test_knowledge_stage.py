from contextlib import contextmanager
import sqlite3
from threading import RLock

import pytest

from nexus import knowledge_stage as stage


class Store:
    """Fixture implementing the existing LearningStore connection contract."""
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.execute("CREATE TABLE learning_proposals (id TEXT PRIMARY KEY, kind TEXT NOT NULL, content TEXT NOT NULL, source TEXT NOT NULL, confidence REAL NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL, reviewed_at TEXT, review_note TEXT)")
            db.execute("CREATE TABLE memories (id TEXT PRIMARY KEY, content TEXT NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL)")

    def connect(self):
        return sqlite3.connect(self.path)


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


@pytest.fixture
def setup(tmp_path):
    return Store(tmp_path / "state.sqlite"), Guardian()


def apply(setup, data=b'{"id":1}\n{"id":2}', **kwargs):
    store, guardian = setup
    meta, _ = stage.manifest("jsonl", data)
    return stage.stage(store, guardian, "jsonl", data,
                       kwargs.pop("expected_digest", meta["digest"]),
                       confirmed=kwargs.pop("confirmed", True), **kwargs)


def counts(store):
    with store.connect() as db:
        return tuple(db.execute("SELECT count(*) FROM " + table).fetchone()[0]
                     for table in ("learning_proposals", "memories"))


def test_persistent_pending_and_idempotent(setup):
    first = apply(setup)
    assert first["created"] == 2 and first["skipped"] == 0
    second = apply(setup)
    assert second["created"] == 0 and second["skipped"] == 2
    store, _ = setup
    assert counts(store) == (2, 0)
    with store.connect() as db:
        assert db.execute("SELECT DISTINCT state,kind,confidence FROM learning_proposals").fetchall() == [("pending", "knowledge", 0.0)]
        assert db.execute("SELECT DISTINCT source FROM learning_proposals").fetchone()[0] == first["source"]


def test_same_batch_duplicate_and_distinct_source(setup):
    result = apply(setup, b'{"id":1}\n{"id":1}')
    assert (result["created"], result["skipped"]) == (1, 1)
    result = apply(setup, b'{"id":1}\n')
    assert result["created"] == 1
    assert counts(setup[0]) == (2, 0)


def test_rejected_is_not_reopened(setup):
    apply(setup)
    with setup[0].connect() as db:
        db.execute("UPDATE learning_proposals SET state='rejected'")
    assert apply(setup)["created"] == 0
    with setup[0].connect() as db:
        assert db.execute("SELECT DISTINCT state FROM learning_proposals").fetchall() == [("rejected",)]


@pytest.mark.parametrize("kwargs,error", [({"confirmed": False}, PermissionError),
                                          ({"expected_digest": "0" * 64}, ValueError),
                                          ({"expected_digest": "é" * 64}, ValueError)])
def test_confirmation_and_digest(setup, kwargs, error):
    with pytest.raises(error):
        apply(setup, **kwargs)
    assert counts(setup[0]) == (0, 0)


def test_guardian_denial(setup):
    setup[1].denied.add("learning.write")
    with pytest.raises(PermissionError):
        apply(setup)
    assert counts(setup[0]) == (0, 0)


def test_revocation_after_preview(setup, monkeypatch):
    original = stage.manifest
    def revoke(*args):
        value = original(*args)
        setup[1].epoch += 1
        return value
    monkeypatch.setattr(stage, "manifest", revoke)
    # Obtain the digest before stage starts and cause another revocation inside it.
    with pytest.raises(PermissionError):
        apply(setup)
    assert counts(setup[0]) == (0, 0)


def test_cancel_rolls_back(setup):
    calls = iter([False, False, True])
    with pytest.raises(stage.ImportCancelled):
        apply(setup, cancelled=lambda: next(calls))
    assert counts(setup[0]) == (0, 0)
    assert apply(setup)["created"] == 2


def test_database_failure_rolls_back(setup):
    with setup[0].connect() as db:
        db.execute("CREATE TRIGGER reject_second BEFORE INSERT ON learning_proposals WHEN NEW.content = '{\"id\":2}' BEGIN SELECT RAISE(ABORT, 'test'); END")
    with pytest.raises(sqlite3.IntegrityError):
        apply(setup)
    assert counts(setup[0]) == (0, 0)


def test_batch_limit(monkeypatch, setup):
    monkeypatch.setattr(stage, "MAX_BATCH_RECORDS", 1)
    with pytest.raises(ValueError):
        apply(setup)
    assert counts(setup[0]) == (0, 0)


def test_manifest_binds_format_and_file():
    a, _ = stage.manifest("jsonl", b'{"id":1}')
    b, _ = stage.manifest("json", b'{"id":1}')
    c, _ = stage.manifest("jsonl", b'{"id":1}\n')
    assert len({a["digest"], b["digest"], c["digest"]}) == 3
