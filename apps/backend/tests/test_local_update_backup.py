import hashlib
import sqlite3
from contextlib import closing

import pytest
from nexus.local_update_backup import snapshot_database, recover_database
from nexus.schema import initialize_schema


def test_snapshot(tmp_path):
    source = tmp_path / "live.db"
    target = tmp_path / "backups" / "snapshot.db"
    initialize_schema(source)
    with closing(sqlite3.connect(source)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE memory (value TEXT)")
        db.execute("INSERT INTO memory VALUES ('preserved')")
        db.commit()
        digest = snapshot_database(source, target)
        assert digest == hashlib.sha256(target.read_bytes()).hexdigest()
        with closing(sqlite3.connect(target)) as backup:
            assert backup.execute("SELECT value FROM memory").fetchall() == [("preserved",)]
        with pytest.raises(FileExistsError):
            snapshot_database(source, target)


def test_missing_source(tmp_path):
    with pytest.raises(FileNotFoundError):
        snapshot_database(tmp_path / "missing.db", tmp_path / "backup.db")


def test_recovery_verifies_exact_bytes_and_never_overwrites(tmp_path):
    source, snapshot, restored = (tmp_path / name for name in ("source.db", "snapshot.db", "restored.db"))
    initialize_schema(source)
    expected = snapshot_database(source, snapshot)
    with pytest.raises(ValueError, match="digest mismatch"):
        recover_database(snapshot, restored, "0" * 64)
    assert not restored.exists()
    recover_database(snapshot, restored, expected)
    from nexus.schema import check_schema
    check_schema(restored)
    with pytest.raises(FileExistsError):
        recover_database(snapshot, restored, expected)

def test_unknown_schema_is_not_published(tmp_path):
    source = tmp_path / "unknown.db"
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("CREATE TABLE schema_version(version INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO schema_version VALUES (99)")
    with pytest.raises(ValueError, match="Unsupported Foundation schema"):
        snapshot_database(source, tmp_path / "snapshot.db")
    assert not (tmp_path / "snapshot.db").exists()
