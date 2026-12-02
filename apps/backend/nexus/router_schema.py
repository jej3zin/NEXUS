"""Additive provider storage shared by older PR snapshots and Foundation databases."""

def profile_tables(provider):
    return {
        f"model_profiles_{provider}": f"""CREATE TABLE IF NOT EXISTS model_profiles_{provider} (
            identity TEXT PRIMARY KEY, profile TEXT NOT NULL, revision INTEGER NOT NULL,
            updated_at TEXT NOT NULL)""",
        f"model_profile_revisions_{provider}": f"""CREATE TABLE IF NOT EXISTS model_profile_revisions_{provider} (
            identity TEXT PRIMARY KEY, revision INTEGER NOT NULL)""",
    }


VECTORS = {"routed_memory_vectors": """CREATE TABLE IF NOT EXISTS routed_memory_vectors (
    space TEXT NOT NULL, memory_id TEXT NOT NULL, digest TEXT NOT NULL,
    vector TEXT NOT NULL, PRIMARY KEY(space,memory_id))"""}

for suffix, event, table, predicate in (
    ("delete", "DELETE", "memories", ""),
    ("revise", "UPDATE OF content", "memories", ""),
    ("archive_insert", "INSERT", "memory_metadata", "WHEN NEW.layer='archived'"),
    ("archive_update", "UPDATE OF layer", "memory_metadata", "WHEN NEW.layer='archived'"),
):
    name = "routed_vector_" + suffix
    column = "OLD.id" if table == "memories" else "NEW.memory_id"
    VECTORS[name] = f"""CREATE TRIGGER IF NOT EXISTS {name} AFTER {event}
        ON {table} {predicate} BEGIN DELETE FROM routed_memory_vectors
        WHERE memory_id={column}; END"""

GROUPS = {"llamacpp": profile_tables("llamacpp"), "localai": profile_tables("localai"), "vectors": VECTORS}


def initialize(db, group):
    db.execute("SAVEPOINT initialize_router_storage")
    try:
        for statement in GROUPS[group].values():
            db.execute(statement)
    except BaseException:
        db.execute("ROLLBACK TO initialize_router_storage")
        raise
    finally:
        db.execute("RELEASE initialize_router_storage")
