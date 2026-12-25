import sqlite3
import pytest
from nexus import library_catalog as catalog
from nexus import library_catalog_progress as progress
from nexus import library_catalog_batch as batch
from nexus.library_inventory import InventoryEntry

@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    catalog.initialize(connection)
    progress.initialize_progress(connection)
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        progress.start_scan(connection, "A")
    yield connection
    connection.close()

def observation(path=b"file", digest="a"*64):
    return (InventoryEntry(path, 3, 1, 2, 3), digest)

def test_atomic_success(db):
    assert batch.publish_batch(db, "A", 1, [observation(), observation(b"other")]) == 2
    assert progress.read_progress(db, "A") == (1, "running", 1)
    assert len(catalog.duplicate_candidates(db, "a"*64, 3)) == 2

def test_atomic_failure(db):
    with pytest.raises(ValueError):
        batch.publish_batch(db, "A", 1, [observation(), observation(b"other", "invalid")])
    assert progress.read_progress(db, "A") == (1, "running", 0)
    assert catalog.duplicate_candidates(db, "a"*64, 3) == []

def test_stale_generation(db):
    with pytest.raises(RuntimeError):
        batch.publish_batch(db, "A", 2, [observation()])
    assert catalog.duplicate_candidates(db, "a"*64, 3) == []

def test_closed_generation(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        progress.checkpoint(db, "A", 1, status="disconnected")
    with pytest.raises(RuntimeError):
        batch.publish_batch(db, "A", 1, [observation()])
    assert catalog.duplicate_candidates(db, "a"*64, 3) == []

@pytest.mark.parametrize("count", [0, 257])
def test_batch_limits(db, count):
    with pytest.raises(ValueError):
        batch.publish_batch(db, "A", 1, [observation()] * count)

def test_existing_transaction(db):
    with db:
        db.execute("BEGIN")
        with pytest.raises(RuntimeError):
            batch.publish_batch(db, "A", 1, [observation()])
        assert db.in_transaction
