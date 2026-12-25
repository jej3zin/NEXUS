import sqlite3
import pytest
from nexus import library_catalog as catalog
from nexus import library_catalog_progress as progress

@pytest.fixture
def db(tmp_path):
    connection = sqlite3.connect(tmp_path / "catalog.db")
    catalog.initialize(connection)
    progress.initialize_progress(connection)
    yield connection
    connection.close()

def start(db, uuid="A"):
    with db:
        db.execute("BEGIN IMMEDIATE")
        return progress.start_scan(db, uuid)

def checkpoint(db, generation, status="running"):
    with db:
        db.execute("BEGIN IMMEDIATE")
        progress.checkpoint(db, "A", generation, status=status)

def test_batches(db):
    generation = start(db)
    checkpoint(db, generation)
    checkpoint(db, generation)
    assert progress.read_progress(db, "A") == (1, "running", 2)

@pytest.mark.parametrize("status", ["interrupted", "disconnected", "complete"])
def test_terminal_state(db, status):
    generation = start(db)
    checkpoint(db, generation)
    checkpoint(db, generation, status)
    assert progress.read_progress(db, "A") == (1, status, 1)
    with pytest.raises(RuntimeError):
        checkpoint(db, generation)

def test_stale_generation(db):
    old = start(db)
    new = start(db)
    assert new == old + 1
    with pytest.raises(RuntimeError):
        checkpoint(db, old)
    assert progress.read_progress(db, "A") == (new, "running", 0)

def test_rollback(db):
    generation = start(db)
    with pytest.raises(RuntimeError):
        with db:
            db.execute("BEGIN IMMEDIATE")
            progress.checkpoint(db, "A", generation)
            raise RuntimeError("abort")
    assert progress.read_progress(db, "A") == (generation, "running", 0)

def test_independent_volumes(db):
    start(db, "B")
    generation = start(db)
    checkpoint(db, generation)
    assert progress.read_progress(db, "B") == (1, "running", 0)

def test_reopen(db):
    generation = start(db)
    checkpoint(db, generation, "interrupted")
    path = db.execute("PRAGMA database_list").fetchone()[2]
    other = sqlite3.connect(path)
    try:
        assert progress.read_progress(other, "A") == (generation, "interrupted", 0)
    finally:
        other.close()

def test_requires_transaction(db):
    with pytest.raises(RuntimeError):
        progress.start_scan(db, "A")

def test_invalid_status(db):
    generation = start(db)
    with pytest.raises(ValueError):
        checkpoint(db, generation, "invalid")

def test_invalid_uuid(db):
    with pytest.raises(ValueError):
        start(db, "../A")

def test_missing_generation(db):
    with pytest.raises(RuntimeError):
        checkpoint(db, 1)
