import sqlite3
import pytest
from nexus import library_catalog as catalog
from nexus.library_inventory import InventoryEntry

DIGEST = "a" * 64

@pytest.fixture
def db(tmp_path):
    with sqlite3.connect(tmp_path / "catalog.db") as connection:
        catalog.initialize(connection)
        yield connection

def entry(path=b"file", size=3):
    return InventoryEntry(path, size, 1, 2, 3)

def test_duplicates(db):
    with db:
        db.execute("BEGIN")
        catalog.record_observation(db, "A", entry(), sha256=DIGEST)
        catalog.record_observation(db, "B", entry(b"other"), sha256=DIGEST)
        catalog.record_observation(db, "C", entry(size=4), sha256=DIGEST)
    assert catalog.duplicate_candidates(db, DIGEST, 3) == [("A", b"file"), ("B", b"other")]

def test_rollback(db):
    with pytest.raises(RuntimeError):
        with db:
            db.execute("BEGIN")
            catalog.record_observation(db, "A", entry(), sha256=DIGEST)
            raise RuntimeError("abort")
    assert catalog.duplicate_candidates(db, DIGEST, 3) == []

def test_requires_transaction(db):
    with pytest.raises(RuntimeError):
        catalog.record_observation(db, "A", entry())

def test_changed_observation_clears_digest(db):
    with db:
        db.execute("BEGIN")
        catalog.record_observation(db, "A", entry(), sha256=DIGEST)
        catalog.record_observation(db, "A", entry(size=4))
    assert catalog.duplicate_candidates(db, DIGEST, 3) == []
    assert db.execute("SELECT size, sha256 FROM catalog_locations").fetchone() == (4, None)

def test_lossless_path(db):
    path = bytes([255])
    with db:
        db.execute("BEGIN")
        catalog.record_observation(db, "A", entry(path), sha256=DIGEST)
    assert catalog.duplicate_candidates(db, DIGEST, 3) == [("A", path)]

@pytest.mark.parametrize("path", [b"", b"/file", b"../file", b"a//b", b"a/./b", bytes([0])])
def test_invalid_path(db, path):
    with db:
        db.execute("BEGIN")
        with pytest.raises(ValueError):
            catalog.record_observation(db, "A", entry(path))

def test_invalid_identity(db):
    with db:
        db.execute("BEGIN")
        with pytest.raises(ValueError):
            catalog.record_observation(db, "../A", entry())
        with pytest.raises(ValueError):
            catalog.record_observation(db, "A", entry(), sha256="invalid")

def test_reopen(tmp_path):
    path = tmp_path / "catalog.db"
    db = sqlite3.connect(path)
    catalog.initialize(db)
    with db:
        db.execute("BEGIN")
        catalog.record_observation(db, "A", entry(), sha256=DIGEST)
    db.close()
    db = sqlite3.connect(path)
    try:
        catalog.initialize(db)
        assert catalog.duplicate_candidates(db, DIGEST, 3) == [("A", b"file")]
    finally:
        db.close()

def test_reject_foreign_database():
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE unrelated (id INTEGER)")
        with pytest.raises(ValueError):
            catalog.initialize(db)
    finally:
        db.close()

def test_reject_unknown_version():
    db = sqlite3.connect(":memory:")
    try:
        db.execute("PRAGMA user_version=99")
        with pytest.raises(ValueError):
            catalog.initialize(db)
    finally:
        db.close()
