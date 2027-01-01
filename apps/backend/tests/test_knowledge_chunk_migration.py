"""Run against the full schema in the official backend environment."""
from contextlib import closing
import sqlite3

from nexus.schema import SCHEMA_VERSION, initialize_schema, check_schema
from nexus.knowledge_chunks import DDL


def test_chunk_migration_preserves_memory(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO memories VALUES ('00000000-0000-0000-0000-000000000001','original','user','2026-12-14')")
        for statement in DDL[1:]:
            name = statement.split()[5]
            db.execute("DROP TRIGGER " + name)
        db.execute("DROP TABLE knowledge_chunk_vectors")
        db.execute("DROP TABLE agent_dot_bindings")
        db.execute("DROP TABLE agent_dot_permissions")
        db.execute("DROP TABLE agent_inference_usage")
        db.execute("UPDATE schema_version SET version=16")
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (SCHEMA_VERSION,)
        assert db.execute("SELECT count(*) FROM agent_inference_usage").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM agent_dot_bindings").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM agent_dot_permissions").fetchone() == (0,)
        assert db.execute("SELECT content FROM memories").fetchone() == ("original",)
        assert db.execute("SELECT count(*) FROM knowledge_chunk_vectors").fetchone() == (0,)


def test_embedding_preference_migration_from_17(tmp_path):
    from nexus import knowledge_embedding_settings as settings
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE knowledge_embedding_settings")
        db.execute("DROP TABLE agent_dot_bindings")
        db.execute("DROP TABLE agent_dot_permissions")
        db.execute("DROP TABLE agent_inference_usage")
        db.execute("UPDATE schema_version SET version=17")
        db.execute("INSERT INTO memories VALUES ('00000000-0000-0000-0000-000000000001','original','user','2026-12-14')")
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (SCHEMA_VERSION,)
        assert db.execute("SELECT count(*) FROM agent_inference_usage").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM agent_dot_bindings").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM agent_dot_permissions").fetchone() == (0,)
        assert db.execute("SELECT content FROM memories").fetchone() == ("original",)
        assert settings._current(db) == {"revision": 0, "preference": None}


def test_lineage_migration_from_18(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE knowledge_lineage")
        db.execute("DROP TABLE agent_dot_bindings")
        db.execute("DROP TABLE agent_dot_permissions")
        db.execute("DROP TABLE agent_inference_usage")
        db.execute("UPDATE schema_version SET version=18")
        db.execute("INSERT INTO memories VALUES ('00000000-0000-0000-0000-000000000001','original','user','2026-12-14')")
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (SCHEMA_VERSION,)
        assert db.execute("SELECT count(*) FROM agent_inference_usage").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM agent_dot_bindings").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM agent_dot_permissions").fetchone() == (0,)
        assert db.execute("SELECT content FROM memories").fetchone() == ("original",)
        assert db.execute("SELECT count(*) FROM knowledge_lineage").fetchone() == (0,)


def test_preference_migration_from_19(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE knowledge_preference_events")
        db.execute("DROP TABLE agent_dot_bindings")
        db.execute("DROP TABLE agent_dot_permissions")
        db.execute("DROP TABLE agent_inference_usage")
        db.execute("UPDATE schema_version SET version=19")
        db.execute("INSERT INTO memories VALUES ('00000000-0000-0000-0000-000000000001','original','user','2026-12-14')")
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (SCHEMA_VERSION,)
        assert db.execute("SELECT count(*) FROM agent_inference_usage").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM agent_dot_bindings").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM agent_dot_permissions").fetchone() == (0,)
        assert db.execute("SELECT content FROM memories").fetchone() == ("original",)
        assert db.execute("SELECT count(*) FROM knowledge_preference_events").fetchone() == (0,)
