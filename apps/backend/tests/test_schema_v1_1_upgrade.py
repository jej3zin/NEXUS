"""Exercise real historical migration steps, without modifying installed profiles."""
from contextlib import closing
import sqlite3
import stat

import pytest
from nexus import schema
from nexus.database_backup import copy_database


NEW_DOMAINS = ("knowledge_chunks", "knowledge_embedding_settings", "knowledge_lineage", "knowledge_preference")


def historical(path, version):
    # Reproduce the historical migration sequence; future tables must be absent.
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO schema_version VALUES (1)")
        for n in range(1, version):
            schema.MIGRATIONS[n](db)
            db.execute("UPDATE schema_version SET version=?", (n+1,))
        assert db.execute("SELECT version FROM schema_version").fetchone() == (version,)
        for domain in NEW_DOMAINS[version-16:]:
            name = schema.SCHEMA_OBJECTS[domain][0].split()[5]
            assert db.execute("SELECT name FROM sqlite_schema WHERE name=?", (name,)).fetchone() is None
        db.executemany("INSERT INTO memories VALUES (?,?,?,?)", [(str(i), f"Memória {i}", "user", "time") for i in range(1000)])
        db.execute("INSERT INTO learning_proposals VALUES ('approved','knowledge','Revisado','source',0.8,'approved','time','time','note')")
        db.execute("INSERT INTO memories VALUES ('approved','Revisado','learning:approved','time')")
        db.execute("INSERT INTO learning_proposals VALUES ('pending','knowledge','Pendente','source',0.0,'pending','time',NULL,NULL)")
        db.execute("INSERT INTO memory_metadata VALUES ('approved','semantic',1,1,NULL,'time')")
        db.execute("INSERT INTO memory_vectors VALUES ('approved','digest','legacy','[1]')")
        db.execute("INSERT INTO routed_memory_vectors VALUES ('legacy','approved','digest','[1]')")
        db.execute("INSERT INTO model_profiles VALUES ('model','{}',7,'time')")
        db.execute("INSERT INTO developer_records VALUES ('review','review','title','body','approved','time')")
        db.execute("UPDATE guardian_state SET stopped=1 WHERE id=1")
        if version >= 17:
            db.execute("INSERT INTO knowledge_chunk_vectors VALUES ('space','approved',0,'digest','[1]')")
        if version >= 18:
            db.execute("INSERT INTO knowledge_embedding_settings VALUES (1,2,NULL)")
        if version >= 19:
            db.execute("INSERT INTO knowledge_lineage VALUES ('a','b','digest','digest','note','time')")
    path.chmod(0o600)


def snapshot(path):
    with closing(sqlite3.connect(path)) as db:
        names = [row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name!='schema_version'")]
        return {name: db.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall() for name in names}


@pytest.mark.parametrize("version", [16,17,18,19])
def test_upgrade_preserves_every_existing_table(tmp_path, version):
    path = tmp_path / "state.db"
    historical(path, version)
    before = snapshot(path)
    schema.initialize_schema(path)
    schema.check_schema(path)
    after = snapshot(path)
    assert {name: after[name] for name in before} == before
    assert all(not after[name] for name in after.keys()-before.keys())
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT version FROM schema_version").fetchone() == (schema.SCHEMA_VERSION,)
    migrated = path.read_bytes()
    schema.initialize_schema(path)
    assert path.read_bytes() == migrated


def test_last_migration_failure_rolls_back_all_new_domains(tmp_path, monkeypatch):
    path = tmp_path / "state.db"
    historical(path, 16)
    before = path.read_bytes()
    original = schema.MIGRATIONS[19]
    def fail(db):
        original(db)
        raise sqlite3.OperationalError("simulated interrupted migration")
    with monkeypatch.context() as patch:
        patch.setitem(schema.MIGRATIONS, 19, fail)
        with pytest.raises(sqlite3.OperationalError, match="simulated interrupted migration"):
            schema.initialize_schema(path)
    assert path.read_bytes() == before
    schema.initialize_schema(path)
    schema.check_schema(path)


def test_incompatible_new_table_rejects_upgrade_without_mutation(tmp_path):
    path = tmp_path / "state.db"
    historical(path, 16)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE knowledge_preference_events (invalid INTEGER)")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="knowledge_preference_events"):
        schema.initialize_schema(path)
    assert path.read_bytes() == before


def test_chunk_invalidation_preserves_canonical_memory_protection(tmp_path):
    path = tmp_path / "state.db"
    historical(path, 16)
    schema.initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        for ident in ("0", "1", "2", "approved"):
            db.execute("INSERT INTO knowledge_chunk_vectors VALUES ('space',?,0,'digest','[1]')", (ident,))
        db.execute("UPDATE memories SET content='changed' WHERE id='0'")
        db.execute("INSERT INTO memory_metadata VALUES ('1','archived',1,0,NULL,'time')")
        db.execute("DELETE FROM memories WHERE id='2'")
        with pytest.raises(sqlite3.IntegrityError, match="protected memory"):
            db.execute("DELETE FROM memories WHERE id='approved'")
        assert db.execute("SELECT memory_id FROM knowledge_chunk_vectors").fetchall() == [("approved",)]
        assert db.execute("SELECT content FROM memories WHERE id='approved'").fetchone() == ("Revisado",)


def test_backup_upgrade_isolated_and_recovery_stays_stopped(tmp_path):
    source = tmp_path / "v16.db"
    target = tmp_path / "v20.db"
    recovered = tmp_path / "recovery.db"
    historical(source, 16)
    original = source.read_bytes()
    with pytest.raises(ValueError, match="current Foundation schema"):
        copy_database(source, recovered, recovery_copy=True)
    assert not recovered.exists()
    copy_database(source, target)
    schema.initialize_schema(target)
    assert source.read_bytes() == original
    with closing(sqlite3.connect(target)) as db, db:
        db.execute("UPDATE guardian_state SET stopped=0 WHERE id=1")
    copy_database(target, recovered, recovery_copy=True)
    schema.check_schema(recovered)
    assert stat.S_IMODE(recovered.stat().st_mode) == 0o600
    before, after = snapshot(target), snapshot(recovered)
    assert before["guardian_state"] == [(1,0)]
    assert after["guardian_state"] == [(1,1)]
    assert {k:v for k,v in before.items() if k!="guardian_state"} == {k:v for k,v in after.items() if k!="guardian_state"}
