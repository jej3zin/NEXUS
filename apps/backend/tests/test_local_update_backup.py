import hashlib
import sqlite3
from contextlib import closing

import pytest
from nexus.local_update_backup import snapshot_database


def test_snapshot(tmp_path):
    source = tmp_path / "live.db"
    target = tmp_path / "backups" / "snapshot.db"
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
