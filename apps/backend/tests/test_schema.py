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


@pytest.mark.parametrize("versions", [[], [99], [1, 2]])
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


def test_migrates_v1_and_rolls_back_incomplete_migration(tmp_path, monkeypatch):
    from nexus.schema import MIGRATIONS, SCHEMA_VERSION

    path = tmp_path / "nexus.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO schema_version VALUES (1)")
        db.execute("CREATE TABLE records (content TEXT)")
        db.execute("INSERT INTO records VALUES ('keep me')")

    def fail_after_write(db):
        db.execute("CREATE TABLE partial (value INTEGER)")
        raise sqlite3.OperationalError("simulated failure")

    with monkeypatch.context() as patch:
        patch.setitem(MIGRATIONS, 1, fail_after_write)
        with pytest.raises(sqlite3.OperationalError, match="simulated failure"):
            initialize_schema(path)

    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (1,)
        assert db.execute("SELECT name FROM sqlite_master WHERE name='partial'").fetchone() is None

    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (SCHEMA_VERSION,)
        assert db.execute("SELECT content FROM records").fetchone() == ("keep me",)


def test_v2_preserves_existing_records_and_provisions_unused_domains(tmp_path):
    from nexus.schema import EXPECTED_OBJECTS, SCHEMA_VERSION

    path = tmp_path / "nexus.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO schema_version VALUES (2)")
        db.execute("CREATE TABLE autonomy_reviews (revision INTEGER PRIMARY KEY, proposal TEXT NOT NULL)")
        db.execute("INSERT INTO autonomy_reviews VALUES (1, '{}')")

    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (SCHEMA_VERSION,)
        assert db.execute("SELECT * FROM autonomy_reviews").fetchall() == [(1, "{}")]
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_schema")}
        assert EXPECTED_OBJECTS.keys() <= names
        db.execute("DROP TRIGGER memory_protected_delete")

    with pytest.raises(ValueError, match="memory_protected_delete"):
        check_schema(path)
    with pytest.raises(ValueError, match="memory_protected_delete"):
        initialize_schema(path)


def test_incompatible_v2_table_rolls_back_entire_migration(tmp_path):
    path = tmp_path / "nexus.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO schema_version VALUES (2)")
        db.execute("CREATE TABLE autonomy_reviews (revision INTEGER PRIMARY KEY)")

    with pytest.raises(ValueError, match="autonomy_reviews"):
        initialize_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (2,)
        assert db.execute("SELECT name FROM sqlite_schema WHERE name='guardian_state'").fetchone() is None


def _create_foundation_v6(path):
    # Reconstruct the official v6 database without the new developer domains.
    from nexus.schema_objects import SCHEMA_OBJECTS, create_domain

    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO schema_version VALUES (6)")
        for domain in SCHEMA_OBJECTS:
            if domain not in {"developer", "developer_runs"}:
                create_domain(db, domain)
        db.execute("INSERT INTO agent_profiles VALUES (?, ?)", ("planner", "{}"))
        db.execute("UPDATE guardian_state SET stopped=1 WHERE id=1")
        db.execute("INSERT INTO specialist_evaluations VALUES (?, ?, ?, ?)",
                   ("existing", "planner", "2026-12-01", "{}"))


def test_developer_migration_from_official_v6_preserves_existing_state(tmp_path):
    from nexus.developer import DeveloperStore
    from nexus.schema import SCHEMA_VERSION

    path = tmp_path / "nexus.db"
    _create_foundation_v6(path)
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (SCHEMA_VERSION,)
        assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (1,)
        assert db.execute("SELECT profile FROM agent_profiles WHERE agent='planner'").fetchone() == ("{}",)
        assert db.execute("SELECT report FROM specialist_evaluations WHERE id='existing'").fetchone() == ("{}",)
    store = DeveloperStore(path)
    key = store.create("issue", "Migration smoke", "Local fixture")
    assert store.list()[0]["id"] == key
    before = path.read_bytes()
    initialize_schema(path)
    assert path.read_bytes() == before


def test_developer_v6_migration_rolls_back_if_run_table_is_incompatible(tmp_path):
    path = tmp_path / "nexus.db"
    _create_foundation_v6(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE developer_runs (id TEXT PRIMARY KEY)")
    with pytest.raises(ValueError, match="developer_runs"):
        initialize_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (6,)
        assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (1,)
        assert db.execute("SELECT name FROM sqlite_schema WHERE name='developer_records'").fetchone() is None
        assert db.execute("SELECT report FROM specialist_evaluations WHERE id='existing'").fetchone() == ("{}",)
