import sqlite3
import pytest
from nexus.guardian import Policy,RuntimeGuardian
from nexus import library_catalog as catalog
from nexus import library_catalog_progress as progress
from nexus import library_catalog_queue as queue
from nexus import library_directory_queue as frontier
from nexus import library_directory_cursor_store as store
from nexus import library_catalog_restore as restore
from nexus.library_inventory import InventoryEntry
from nexus.library_directory_cursor import DirectoryCursor

@pytest.fixture
def source(tmp_path):
    path=tmp_path/"source.db"
    with sqlite3.connect(path) as db:
        catalog.initialize(db)
        progress.initialize_progress(db)
        queue.initialize_queue(db)
        frontier.initialize_frontier(db)
        store.initialize_cursors(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            progress.start_scan(db,"A")
            frontier.seed_frontier(db,"A",1)
            queue.stage_entries(db,"A",1,[InventoryEntry(b"a",3,1,2,3)])
            store.save_cursor(db,"A",1,b"",None,DirectoryCursor((1,2,3,4,5),b"a"))
    return path

def guardian(tmp_path,allowed=True):
    return RuntimeGuardian(tmp_path/"guardian.db",Policy(allowed=frozenset({restore.RESTORE} if allowed else ())))

def test_recovery(tmp_path,source):
    dest=tmp_path/"recovered.db"
    assert restore.guarded_restore(guardian(tmp_path),source,dest,cancelled=lambda:False)==dest
    with sqlite3.connect(dest) as db:
        assert progress.read_progress(db,"A")== (1,"interrupted",0)
        assert db.execute("SELECT relative_path FROM catalog_pending").fetchall()==[(b"a",)]
        assert db.execute("SELECT after_name FROM catalog_directory_cursors").fetchall()==[(b"a",)]
        assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
    with sqlite3.connect(source) as db:
        assert progress.read_progress(db,"A")== (1,"running",0)

@pytest.mark.parametrize("suffix",["","-wal","-shm","-journal"])
def test_existing(tmp_path,source,suffix):
    dest=tmp_path/"recovered.db"
    existing=tmp_path/("recovered.db"+suffix)
    existing.write_bytes(b"preserve")
    with pytest.raises(FileExistsError):
        restore.guarded_restore(guardian(tmp_path),source,dest,cancelled=lambda:False)
    assert existing.read_bytes()==b"preserve"

def test_denied(tmp_path,source):
    dest=tmp_path/"recovered.db"
    with pytest.raises(PermissionError):
        restore.guarded_restore(guardian(tmp_path,False),source,dest,cancelled=lambda:False)
    assert not dest.exists()

def test_cancelled(tmp_path,source):
    dest=tmp_path/"recovered.db"
    with pytest.raises(PermissionError):
        restore.guarded_restore(guardian(tmp_path),source,dest,cancelled=lambda:True)
    assert not dest.exists()

def test_corrupt(tmp_path):
    source=tmp_path/"corrupt.db"
    source.write_bytes(b"not a database")
    dest=tmp_path/"recovered.db"
    with pytest.raises(sqlite3.DatabaseError):
        restore.guarded_restore(guardian(tmp_path),source,dest,cancelled=lambda:False)
    assert not dest.exists()
