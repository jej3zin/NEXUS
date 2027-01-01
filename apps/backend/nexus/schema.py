"""Transactional migrations for the Foundation SQLite database."""

from contextlib import closing
import os
import re
from pathlib import Path
import sqlite3
import stat

from nexus.schema_objects import AUDIT_INDEXES, SCHEMA_OBJECTS, create_domain


def _migrate_guardian_state(db: sqlite3.Connection) -> None:
    db.execute("CREATE TABLE IF NOT EXISTS guardian_audit (id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, action TEXT NOT NULL, decision TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS guardian_state (id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL)")
    db.execute("INSERT OR IGNORE INTO guardian_state VALUES (1,0)")


def _migrate_persistent_domains(db: sqlite3.Connection) -> None:
    for domain in SCHEMA_OBJECTS:
        if domain not in {"developer", "developer_runs", "knowledge_chunks", "knowledge_embedding_settings", "knowledge_lineage", "knowledge_preference", "agent_dot_bindings", "agent_dot_permissions", "agent_inference_usage", "project_dot_reservations", "project_dot_dispatch"}:
            create_domain(db, domain)


def _migrate_agent_profiles(db: sqlite3.Connection) -> None:
    create_domain(db, "agent_profiles")


def _migrate_agent_audit(db: sqlite3.Connection) -> None:
    create_domain(db, "agent_execution_audit")


def _migrate_specialist_evaluations(db: sqlite3.Connection) -> None:
    create_domain(db, "specialist_evaluations")


def _migrate_workspace(db: sqlite3.Connection) -> None:
    create_domain(db, "workspace")


def _migrate_workspace_vault(db: sqlite3.Connection) -> None:
    create_domain(db, "workspace_vault")


def _migrate_workspace_sync(db: sqlite3.Connection) -> None:
    create_domain(db, "workspace_sync")


def _migrate_agenda(db: sqlite3.Connection) -> None:
    create_domain(db, "agenda")


def _migrate_model_router_alternates(db: sqlite3.Connection) -> None:
    create_domain(db, "model_router_alternates")


def _migrate_routed_memory(db: sqlite3.Connection) -> None:
    create_domain(db, "routed_memory")


def _migrate_developer_domains(db: sqlite3.Connection) -> None:
    # Preserve the historical Foundation migrations. Experimental Developer
    # records may exist, but prior approvals are not portable authority.
    create_domain(db, "developer")
    create_domain(db, "developer_runs")
    for domain in ("developer", "developer_runs"):
        for statement in SCHEMA_OBJECTS[domain]:
            name = re.match(r"CREATE TABLE IF NOT EXISTS (\w+)", statement).group(1)
            row = db.execute("SELECT type,sql FROM sqlite_schema WHERE name=?", (name,)).fetchone()
            if row is None or row[0] != "table" or _normalized(row[1]) != _normalized(statement):
                raise ValueError(f"Incompatible Foundation schema object: {name}")
    db.execute("UPDATE developer_records SET state='open' WHERE state='approved'")
    db.execute("UPDATE developer_runs SET state='interrupted', duration_ms=NULL, exit_code=NULL, log=NULL, log_sha256=NULL WHERE state='running'")


def _migrate_technology_reviews(db):
    create_domain(db, "technology_reviews")


def _migrate_strategic_reviews(db):
    create_domain(db, "strategic_reviews")


def _migrate_daily_journals(db):
    create_domain(db, "daily_journals")


def _migrate_knowledge_chunks(db):
    create_domain(db, "knowledge_chunks")


def _migrate_knowledge_embedding_settings(db):
    create_domain(db, "knowledge_embedding_settings")


def _migrate_knowledge_lineage(db):
    create_domain(db, "knowledge_lineage")


def _migrate_knowledge_preference(db):
    create_domain(db, "knowledge_preference")


def _migrate_agent_dot_bindings(db):
    create_domain(db, "agent_dot_bindings")


def _migrate_agent_dot_permissions(db):
    create_domain(db, "agent_dot_permissions")


def _migrate_agent_usage(db):
    create_domain(db, "agent_inference_usage")


def _migrate_project_dot_reservations(db):
    create_domain(db, "project_dot_reservations")


def _migrate_project_dot_dispatch(db):
    # No backfill. A historical hold cannot prove that no request was sent.
    create_domain(db, "project_dot_dispatch")


def _migrate_audit_indexes(db):
    # Check table shapes before indexing a migrated or incompatible snapshot.
    check_current_objects(db, include_indexes=False)
    for statement in AUDIT_INDEXES.values():
        db.execute(statement)


MIGRATIONS = {1: _migrate_guardian_state, 2: _migrate_persistent_domains, 3: _migrate_agent_profiles, 4: _migrate_agent_audit, 5: _migrate_specialist_evaluations, 6: _migrate_workspace, 7: _migrate_workspace_vault, 8: _migrate_workspace_sync, 9: _migrate_agenda, 10: _migrate_model_router_alternates, 11: _migrate_routed_memory, 12: _migrate_developer_domains, 13: _migrate_technology_reviews, 14: _migrate_strategic_reviews, 15: _migrate_daily_journals, 16: _migrate_knowledge_chunks, 17: _migrate_knowledge_embedding_settings, 18: _migrate_knowledge_lineage, 19: _migrate_knowledge_preference, 20: _migrate_agent_dot_bindings, 21: _migrate_agent_dot_permissions, 22: _migrate_agent_usage, 23: _migrate_project_dot_reservations, 24: _migrate_project_dot_dispatch, 25: _migrate_audit_indexes}
SCHEMA_VERSION = 26
SUPPORTED_SNAPSHOT_VERSIONS = frozenset(MIGRATIONS) | {SCHEMA_VERSION}


def read_schema_version(db: sqlite3.Connection) -> int:
    rows = db.execute("SELECT version FROM schema_version").fetchall()
    if len(rows) != 1 or rows[0][0] not in SUPPORTED_SNAPSHOT_VERSIONS:
        raise ValueError("Unsupported Foundation schema; restore a compatible snapshot")
    return rows[0][0]


def _check_file(path: Path) -> None:
    meta = path.lstat()
    if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid():
        raise ValueError("Unsafe Foundation database")


def check_schema(path: Path) -> None:
    _check_file(path)
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)) as db:
        if read_schema_version(db) != SCHEMA_VERSION:
            raise ValueError("Unsupported Foundation schema; start the backend to apply migrations")
        check_current_objects(db)


def _normalized(sql: str) -> str:
    return " ".join(sql.split()).replace(" IF NOT EXISTS ", " ", 1)


EXPECTED_OBJECTS = {
    match.group(2): _normalized(statement)
    for statements in (*SCHEMA_OBJECTS.values(), AUDIT_INDEXES.values())
    for statement in statements
    if (match := re.match(r"CREATE (TABLE|TRIGGER|INDEX) IF NOT EXISTS (\w+)", statement))
}


def check_current_objects(db: sqlite3.Connection, *, include_indexes=True) -> None:
    objects = dict(db.execute("SELECT name, sql FROM sqlite_schema WHERE type IN ('table', 'trigger', 'index') AND sql IS NOT NULL"))
    for name, definition in EXPECTED_OBJECTS.items():
        if not include_indexes and definition.startswith("CREATE INDEX "):
            continue
        if name not in objects or _normalized(objects[name]) != definition:
            raise ValueError(f"Incompatible Foundation schema object: {name}")
    if db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() not in ((0,), (1,)):
        raise ValueError("Invalid Foundation Guardian schema")


def initialize_schema(path: Path) -> None:
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        created = False
    else:
        os.close(fd)
        created = True

    _check_file(path)
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if created:
            db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO schema_version VALUES (1)")
        version = read_schema_version(db)
        unchanged = not created and version == SCHEMA_VERSION
        while version < SCHEMA_VERSION:
            MIGRATIONS[version](db)
            version += 1
            db.execute("UPDATE schema_version SET version=?", (version,))
        check_current_objects(db)
        if unchanged:
            # An empty IMMEDIATE commit would still contend with audit readers
            # in DELETE mode. Keep validation inside the writer reservation.
            db.rollback()
