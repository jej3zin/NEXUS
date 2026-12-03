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


def test_v10_migrates_provider_catalogs_without_changing_ollama(tmp_path):
    from nexus.schema import SCHEMA_VERSION
    from nexus.schema_objects import SCHEMA_OBJECTS
    path=tmp_path/"nexus.db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO model_profiles VALUES ('keep','{}',7,'time')")
        db.execute("INSERT INTO model_profile_revisions VALUES ('keep',7)")
        for name in ("model_profiles_llamacpp","model_profile_revisions_llamacpp","model_profiles_localai","model_profile_revisions_localai"):
            db.execute("DROP TABLE "+name)
        db.execute("UPDATE schema_version SET version=10")
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone()==(SCHEMA_VERSION,)
        assert db.execute("SELECT * FROM model_profiles").fetchall()==[("keep","{}",7,"time")]
        assert db.execute("SELECT * FROM model_profile_revisions").fetchall()==[("keep",7)]
        assert db.execute("SELECT count(*) FROM model_profiles_llamacpp").fetchone()==(0,)
        assert db.execute("SELECT count(*) FROM model_profiles_localai").fetchone()==(0,)


def test_v10_invalid_alternate_table_rolls_back_migration(tmp_path):
    path=tmp_path/"nexus.db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        for name in ("model_profiles_llamacpp","model_profile_revisions_llamacpp","model_profiles_localai","model_profile_revisions_localai"):
            db.execute("DROP TABLE "+name)
        db.execute("CREATE TABLE model_profiles_localai (bad INTEGER)")
        db.execute("UPDATE schema_version SET version=10")
    with pytest.raises(ValueError,match="model_profiles_localai"):
        initialize_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone()==(10,)
        assert db.execute("SELECT name FROM sqlite_schema WHERE name='model_profiles_llamacpp'").fetchone() is None


def test_v11_adds_routed_cache_without_moving_canonical_memory(tmp_path):
    from nexus.schema import SCHEMA_VERSION
    path=tmp_path/"nexus.db"
    initialize_schema(path)
    from nexus.memory import MemoryStore
    memory=MemoryStore(path)
    row=memory.add("Keep canonical memory")
    with closing(sqlite3.connect(path)) as db,db:
        db.execute("INSERT INTO memory_vectors VALUES (?,?,?,?)",(row["id"],"old","legacy","[1]"))
        db.execute("DROP TABLE routed_memory_vectors")
        for name in ("routed_vector_delete","routed_vector_revise","routed_vector_archive_insert","routed_vector_archive_update"):
            db.execute("DROP TRIGGER "+name)
        db.execute("UPDATE schema_version SET version=11")
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone()==(SCHEMA_VERSION,)
        assert db.execute("SELECT content FROM memories WHERE id=?",(row["id"],)).fetchone()==("Keep canonical memory",)
        assert db.execute("SELECT model FROM memory_vectors").fetchone()==("legacy",)
        assert db.execute("SELECT count(*) FROM routed_memory_vectors").fetchone()==(0,)
