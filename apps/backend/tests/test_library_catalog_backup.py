from contextlib import closing, contextmanager, nullcontext
import sqlite3
import pytest
from nexus import library_catalog as catalog
from nexus import library_catalog_progress as progress
from nexus.library_catalog_backup import snapshot_catalog
from nexus.library_inventory import InventoryEntry

@pytest.fixture
def source(tmp_path):
    path = tmp_path / "source.db"
    with closing(sqlite3.connect(path)) as db:
        catalog.initialize(db)
        progress.initialize_progress(db)
        db.execute("PRAGMA journal_mode=WAL")
        with db:
            db.execute("BEGIN")
            progress.start_scan(db, "A")
            catalog.record_observation(db, "A", InventoryEntry(b"file",3,1,2,3), sha256="a"*64)
        yield path, db

def backup(source, destination, **kwargs):
    snapshot_catalog(source, destination,
        cancelled=kwargs.pop("cancelled", lambda: False),
        publication=kwargs.pop("publication", nullcontext), **kwargs)

def test_online_snapshot(source, tmp_path):
    path, original = source
    destination = tmp_path / "copy.db"
    backup(path, destination)
    with closing(sqlite3.connect(destination)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert catalog.duplicate_candidates(db, "a"*64, 3) == [("A", b"file")]
        assert progress.read_progress(db, "A") == (1, "interrupted", 0)
    assert progress.read_progress(original, "A") == (1, "running", 0)
    assert destination.stat().st_mode & 0o777 == 0o600

def test_existing_destination(source, tmp_path):
    destination = tmp_path / "copy.db"
    destination.write_bytes(b"preserve")
    with pytest.raises(FileExistsError):
        backup(source[0], destination)
    assert destination.read_bytes() == b"preserve"

def test_cancelled(source, tmp_path):
    destination = tmp_path / "copy.db"
    with pytest.raises(PermissionError):
        backup(source[0], destination, cancelled=lambda: True)
    assert not destination.exists()

def test_publication_denied(source, tmp_path):
    destination = tmp_path / "copy.db"
    @contextmanager
    def deny():
        raise PermissionError("revoked")
        yield
    with pytest.raises(PermissionError):
        backup(source[0], destination, publication=deny)
    assert not destination.exists()

def test_invalid_schema(tmp_path):
    path = tmp_path / "invalid.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA user_version=1")
    destination = tmp_path / "copy.db"
    with pytest.raises(ValueError):
        backup(path, destination)
    assert not destination.exists()

def test_corrupt_source(tmp_path):
    path = tmp_path / "corrupt.db"
    path.write_bytes(b"not a sqlite database")
    destination = tmp_path / "copy.db"
    with pytest.raises(sqlite3.DatabaseError):
        backup(path, destination)
    assert not destination.exists()

def test_destination_race(source, tmp_path):
    destination = tmp_path / "copy.db"
    @contextmanager
    def race():
        destination.write_bytes(b"preserve")
        yield
    with pytest.raises(FileExistsError):
        backup(source[0], destination, publication=race)
    assert destination.read_bytes() == b"preserve"
