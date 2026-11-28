from contextlib import closing
from pathlib import Path
import os
import sqlite3
import stat

import pytest

from nexus.schema import check_schema, initialize_schema


def test_new_schema_is_private_and_compatible(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    check_schema(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    before = path.read_bytes()
    initialize_schema(path)
    assert path.read_bytes() == before


@pytest.mark.parametrize("versions", [[], [2], [1, 2]])
def test_unknown_schema_is_not_modified(tmp_path, versions):
    path = tmp_path / "nexus.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        db.executemany("INSERT INTO schema_version VALUES (?)", [(v,) for v in versions])
    before = path.read_bytes()
    with pytest.raises(ValueError, match="Unsupported Foundation schema"):
        initialize_schema(path)
    assert path.read_bytes() == before


def test_unversioned_database_is_not_modified(tmp_path):
    path = tmp_path / "nexus.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE records (value TEXT)")
        db.execute("INSERT INTO records VALUES ('preserve')")
    before = path.read_bytes()
    with pytest.raises(sqlite3.Error):
        initialize_schema(path)
    assert path.read_bytes() == before


def test_symlink_and_missing_health_check_are_rejected(tmp_path):
    path = tmp_path / "nexus.db"
    with pytest.raises(FileNotFoundError):
        check_schema(path)
    assert not path.exists()
    real = tmp_path / "other.db"
    initialize_schema(real)
    path.symlink_to(real)
    before = real.read_bytes()
    with pytest.raises(ValueError, match="Unsafe Foundation database"):
        initialize_schema(path)
    assert real.read_bytes() == before
