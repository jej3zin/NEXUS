import sqlite3
from dataclasses import replace
import pytest
from nexus import library_catalog as catalog
from nexus.library_catalog_resume import plan_resume
from nexus.library_inventory import InventoryEntry

ENTRY = InventoryEntry(b"file", 3, 1, 2, 3)
DIGEST = "a"*64

@pytest.fixture
def db(tmp_path):
    connection = sqlite3.connect(tmp_path / "catalog.db")
    catalog.initialize(connection)
    with connection:
        connection.execute("BEGIN")
        catalog.record_observation(connection, "A", ENTRY, sha256=DIGEST)
    yield connection
    connection.close()

def test_previously_observed(db):
    plan = plan_resume(db, "A", [ENTRY])
    assert plan.previously_observed == (ENTRY,)
    assert plan.requires_hash == ()

@pytest.mark.parametrize("change", [{"size":4}, {"mtime_ns":5}, {"ctime_ns":6}, {"inode":7}, {"path":b"other"}])
def test_changed(db, change):
    item = replace(ENTRY, **change)
    assert plan_resume(db, "A", [item]).requires_hash == (item,)

def test_other_volume(db):
    assert plan_resume(db, "B", [ENTRY]).requires_hash == (ENTRY,)

def test_force_rehash(db):
    assert plan_resume(db, "A", [ENTRY], force_rehash=True).requires_hash == (ENTRY,)

def test_no_digest(db):
    with db:
        db.execute("BEGIN")
        catalog.record_observation(db, "A", ENTRY)
    assert plan_resume(db, "A", [ENTRY]).requires_hash == (ENTRY,)

def test_reopen(db):
    path = db.execute("PRAGMA database_list").fetchone()[2]
    other = sqlite3.connect(path)
    try:
        assert plan_resume(other, "A", [ENTRY]).previously_observed == (ENTRY,)
    finally:
        other.close()

@pytest.mark.parametrize("kwargs", [{"limit":0}, {"limit":257}, {"force_rehash":1}])
def test_invalid_options(db, kwargs):
    with pytest.raises(ValueError):
        plan_resume(db, "A", [ENTRY], **kwargs)

def test_batch_limit(db):
    with pytest.raises(ValueError):
        plan_resume(db, "A", [ENTRY, ENTRY], limit=1)
