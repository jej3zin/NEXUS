"""Version 3 persistent SQLite objects, in dependency order."""

from nexus.knowledge_chunks import DDL as KNOWLEDGE_CHUNK_DDL
from nexus.knowledge_embedding_settings import DDL as KNOWLEDGE_EMBEDDING_DDL
from nexus.knowledge_lineage import DDL as KNOWLEDGE_LINEAGE_DDL
from nexus.knowledge_preference import DDL as KNOWLEDGE_PREFERENCE_DDL

# The exact same expression is required for the SQLite index and both readers.
# NULL is an ordinary Dot. Empty text denotes ambiguous ownership and blocks
# admission, even when that row lies outside the visible history.
DOT_OWNER_SQL = """CASE WHEN NOT json_valid(intent) THEN ''
WHEN json_type(intent,'$.review_id') IS NOT 'text' THEN ''
WHEN json_type(intent,'$.project_ref') IS NULL THEN NULL
WHEN json_type(intent,'$.project_ref.project_id') IS NOT 'text' THEN ''
WHEN length(json_extract(intent,'$.project_ref.project_id')) != 36 THEN ''
ELSE json_extract(intent,'$.project_ref.project_id')
END"""

AUDIT_INDEXES = {
    "agent_dot_bindings": f"CREATE INDEX IF NOT EXISTS dot_owner_idx ON agent_dot_bindings({DOT_OWNER_SQL})",
    "agent_execution_audit": "CREATE INDEX IF NOT EXISTS agent_event_task_idx ON agent_execution_events(task_id)",
    "agent_inference_usage": "CREATE INDEX IF NOT EXISTS agent_usage_task_idx ON agent_inference_usage(task_id)",
    "project_dot_reservations": "CREATE INDEX IF NOT EXISTS dot_reservation_project_idx ON project_dot_reservations(project_id)",
    "projects": "CREATE INDEX IF NOT EXISTS strategic_event_project_idx ON strategic_events(project_id)",
}

SCHEMA_OBJECTS = {
    "agenda": (
        """CREATE TABLE IF NOT EXISTS agenda_collection (
        name TEXT PRIMARY KEY CHECK(name='agenda'),
        revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 9007199254740991),
        items TEXT NOT NULL, updated_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS agenda_deliveries (
        event TEXT NOT NULL, day TEXT NOT NULL, zone TEXT NOT NULL, claimed_at TEXT NOT NULL,
        PRIMARY KEY(event,day,zone))""",
    ),
    "workspace": (
        """CREATE TABLE IF NOT EXISTS workspace_collections (
        name TEXT PRIMARY KEY CHECK(name IN ('notes','decisions','tables')),
        revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 9007199254740991),
        items TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    ),
    "workspace_vault": (
        """CREATE TABLE IF NOT EXISTS workspace_vault_exports (
        note_id TEXT NOT NULL, base_digest TEXT NOT NULL, original BLOB NOT NULL,
        created_at TEXT NOT NULL, PRIMARY KEY(note_id,base_digest))""",
        """CREATE TABLE IF NOT EXISTS workspace_vault_checkpoints (
        note_id TEXT NOT NULL, base_digest TEXT NOT NULL, digest TEXT NOT NULL,
        content BLOB NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(note_id,base_digest,digest))""",
    ),
    "workspace_sync": (
        """CREATE TABLE IF NOT EXISTS workspace_vault_sync (
        note_id TEXT NOT NULL, base_digest TEXT NOT NULL, checkpoint_digest TEXT NOT NULL,
        PRIMARY KEY(note_id,base_digest))""",
    ),
    "guardian": (
        """CREATE TABLE IF NOT EXISTS guardian_audit (id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, action TEXT NOT NULL, decision TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS guardian_state (id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL)""",
        """INSERT OR IGNORE INTO guardian_state VALUES (1,0)""",
    ),
    "developer": (
        """CREATE TABLE IF NOT EXISTS developer_records (id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS developer_review_refs (record_id TEXT PRIMARY KEY REFERENCES developer_records(id), workspace TEXT NOT NULL, base_sha TEXT NOT NULL, head_sha TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS developer_events (id TEXT PRIMARY KEY, record_id TEXT NOT NULL REFERENCES developer_records(id), event TEXT NOT NULL, created_at TEXT NOT NULL)""",
    ),
    "developer_runs": (
        """CREATE TABLE IF NOT EXISTS developer_runs (
        id TEXT PRIMARY KEY, workspace TEXT NOT NULL, commit_sha TEXT NOT NULL,
        manifest TEXT NOT NULL, state TEXT NOT NULL, started_at TEXT NOT NULL,
        duration_ms INTEGER, exit_code INTEGER, log TEXT, log_sha256 TEXT)""",
    ),
    "memory": (
        """CREATE TABLE IF NOT EXISTS memories (
            id TEXT PRIMARY KEY, content TEXT NOT NULL,
            source TEXT NOT NULL, created_at TEXT NOT NULL
        )""",
    ),
    "agent_controls": (
        """CREATE TABLE IF NOT EXISTS agent_availability (kind TEXT, name TEXT, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), PRIMARY KEY(kind,name))""",
        """CREATE TABLE IF NOT EXISTS agent_availability_epoch (agent TEXT PRIMARY KEY, revision INTEGER NOT NULL)""",
    ),
    "agent_profiles": (
        """CREATE TABLE IF NOT EXISTS agent_profiles (agent TEXT PRIMARY KEY, profile TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS agent_profile_events (id INTEGER PRIMARY KEY, agent TEXT NOT NULL, timestamp TEXT NOT NULL, revision INTEGER NOT NULL)""",
    ),
    "projects": (
        """CREATE TABLE IF NOT EXISTS strategic_projects (
        id TEXT PRIMARY KEY, objective TEXT NOT NULL, state TEXT NOT NULL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS strategic_tasks (
        project_id TEXT NOT NULL, key TEXT NOT NULL, definition TEXT NOT NULL,
        state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        claim TEXT, result TEXT, PRIMARY KEY(project_id,key))""",
        """CREATE TABLE IF NOT EXISTS strategic_events (
        id INTEGER PRIMARY KEY, project_id TEXT NOT NULL, task_key TEXT,
        action TEXT NOT NULL, timestamp TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS strategic_control (project_id TEXT PRIMARY KEY, revision INTEGER NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS strategic_metadata (
        project_id TEXT PRIMARY KEY, plan TEXT NOT NULL)""",
    ),
    "agents": (
        """CREATE TABLE IF NOT EXISTS agent_tasks (id TEXT PRIMARY KEY, agent TEXT NOT NULL, goal TEXT NOT NULL, state TEXT NOT NULL, result TEXT, created_at TEXT NOT NULL)""",
    ),
    "agent_dot_bindings": (
        """CREATE TABLE IF NOT EXISTS agent_dot_bindings (
        task_id TEXT PRIMARY KEY REFERENCES agent_tasks(id),
        review_id TEXT NOT NULL UNIQUE, intent TEXT NOT NULL)""",
    ),
    "agent_dot_permissions": (
        """CREATE TABLE IF NOT EXISTS agent_dot_permissions (
        id TEXT PRIMARY KEY, descriptor TEXT NOT NULL, audit_id INTEGER NOT NULL)""",
    ),
    "agent_execution_audit": (
        """CREATE TABLE IF NOT EXISTS agent_execution_events (
        id INTEGER PRIMARY KEY, task_id TEXT NOT NULL, agent TEXT NOT NULL,
        state TEXT NOT NULL, timestamp TEXT NOT NULL)""",
        """CREATE TRIGGER IF NOT EXISTS agent_task_created AFTER INSERT ON agent_tasks
        BEGIN
            INSERT INTO agent_execution_events(task_id,agent,state,timestamp)
            VALUES(NEW.id,NEW.agent,NEW.state,strftime('%Y-%m-%dT%H:%M:%f+00:00','now'));
            DELETE FROM agent_execution_events WHERE id <= (SELECT max(id)-2000 FROM agent_execution_events);
        END""",
        """CREATE TRIGGER IF NOT EXISTS agent_task_transition AFTER UPDATE OF state ON agent_tasks
        WHEN OLD.state != NEW.state BEGIN
            INSERT INTO agent_execution_events(task_id,agent,state,timestamp)
            VALUES(NEW.id,NEW.agent,NEW.state,strftime('%Y-%m-%dT%H:%M:%f+00:00','now'));
            DELETE FROM agent_execution_events WHERE id <= (SELECT max(id)-2000 FROM agent_execution_events);
        END""",
    ),
    "project_dot_reservations": (
        """CREATE TABLE IF NOT EXISTS project_dot_reservations (
        task_id TEXT PRIMARY KEY NOT NULL REFERENCES agent_dot_bindings(task_id),
        project_id TEXT NOT NULL REFERENCES strategic_projects(id),
        wall_us INTEGER NOT NULL CHECK(typeof(wall_us)='integer' AND wall_us BETWEEN 1 AND 86400000000),
        tokens INTEGER NOT NULL CHECK(typeof(tokens)='integer' AND tokens BETWEEN 0 AND 1049088),
        status TEXT NOT NULL CHECK(status IN ('held','partial','measured')))""",
    ),
    "project_dot_dispatch": (
        """CREATE TABLE IF NOT EXISTS project_dot_dispatch (
        task_id TEXT PRIMARY KEY NOT NULL REFERENCES project_dot_reservations(task_id),
        binding_sha256 TEXT NOT NULL CHECK(length(binding_sha256)=64),
        phase TEXT NOT NULL CHECK(phase IN ('pending','started','cancelled','failed','interrupted')),
        changed_at TEXT NOT NULL)""",
        """CREATE TRIGGER IF NOT EXISTS project_dot_dispatch_once BEFORE UPDATE ON project_dot_dispatch
        WHEN OLD.phase!='pending' OR NEW.phase='pending' OR NEW.task_id!=OLD.task_id
             OR NEW.binding_sha256!=OLD.binding_sha256
        BEGIN SELECT RAISE(ABORT,'invalid project dispatch transition'); END""",
        """CREATE TRIGGER IF NOT EXISTS project_dot_release AFTER UPDATE OF state ON agent_tasks
        WHEN OLD.state IN ('queued','running','stopping')
             AND NEW.state IN ('cancelled','failed','interrupted') AND NEW.result IS NULL
        BEGIN
            UPDATE project_dot_dispatch
            SET phase=NEW.state, changed_at=strftime('%Y-%m-%dT%H:%M:%f+00:00','now')
            WHERE task_id=NEW.id AND phase='pending'
              AND EXISTS (SELECT 1 FROM project_dot_reservations WHERE task_id=NEW.id AND status='held')
              AND NOT EXISTS (SELECT 1 FROM agent_inference_usage WHERE task_id=NEW.id);
        END""",
    ),
    "agent_inference_usage": (
        """CREATE TABLE IF NOT EXISTS agent_inference_usage (
        id INTEGER PRIMARY KEY, task_id TEXT NOT NULL REFERENCES agent_tasks(id),
        wall_us INTEGER NOT NULL CHECK(typeof(wall_us)='integer' AND wall_us BETWEEN 1 AND 86400000000),
        input_tokens INTEGER CHECK(input_tokens IS NULL OR
            (typeof(input_tokens)='integer' AND input_tokens BETWEEN 0 AND 1048576)),
        output_tokens INTEGER CHECK(output_tokens IS NULL OR
            (typeof(output_tokens)='integer' AND output_tokens BETWEEN 0 AND 512)))""",
    ),
    "specialist_evaluations": (
        """CREATE TABLE IF NOT EXISTS specialist_evaluations (id TEXT PRIMARY KEY, agent TEXT NOT NULL, timestamp TEXT NOT NULL, report TEXT NOT NULL)""",
    ),
    "daily_journals": (
        """CREATE TABLE IF NOT EXISTS daily_journal_control (
        id INTEGER PRIMARY KEY CHECK(id=1), generation INTEGER NOT NULL)""",
        """INSERT OR IGNORE INTO daily_journal_control VALUES (1,0)""",
        """CREATE TABLE IF NOT EXISTS daily_journals (
        day TEXT NOT NULL, zone TEXT NOT NULL,
        entry_id TEXT NOT NULL, summary TEXT NOT NULL,
        created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
        PRIMARY KEY(day,zone))""",
    ),
    "strategic_reviews": (
        """CREATE TABLE IF NOT EXISTS strategic_reviews (
        project_id TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 100),
        review TEXT NOT NULL,
        conclusion TEXT NOT NULL CHECK(conclusion IN ('endorsed','rejected','deferred')),
        reason TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(project_id,revision))""",
    ),
    "technology_reviews": (
        """CREATE TABLE IF NOT EXISTS technology_reviews (
        event INTEGER PRIMARY KEY, technology TEXT NOT NULL,
        revision TEXT NOT NULL, digest TEXT NOT NULL,
        state TEXT NOT NULL, rationale TEXT NOT NULL,
        created_at TEXT NOT NULL)""",
    ),
    "integrations": (
        """CREATE TABLE IF NOT EXISTS integration_manifests (id TEXT PRIMARY KEY, manifest TEXT NOT NULL)""",
    ),
    "research": (
        """CREATE TABLE IF NOT EXISTS research_evidence (
            id TEXT PRIMARY KEY, repository TEXT NOT NULL, revision TEXT NOT NULL,
            filename TEXT NOT NULL, blob_sha TEXT NOT NULL, digest TEXT NOT NULL,
            license_reported TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL
        )""",
    ),
    "autonomy_preview": (
        """CREATE TABLE IF NOT EXISTS autonomy_reviews (revision INTEGER PRIMARY KEY, proposal TEXT NOT NULL)""",
    ),
    "skills": (
        """CREATE TABLE IF NOT EXISTS skill_versions (
        slug TEXT NOT NULL, version INTEGER NOT NULL, description TEXT NOT NULL,
        operation TEXT NOT NULL, learning_id TEXT NOT NULL, source_digest TEXT NOT NULL,
        state TEXT NOT NULL, evaluation TEXT, review_note TEXT, created_at TEXT NOT NULL,
        PRIMARY KEY(slug, version))""",
        """CREATE TABLE IF NOT EXISTS skill_recipes (
        slug TEXT NOT NULL, version INTEGER NOT NULL, dependencies TEXT NOT NULL,
        fixtures TEXT NOT NULL, PRIMARY KEY(slug,version))""",
        """CREATE TABLE IF NOT EXISTS skill_active (
        slug TEXT PRIMARY KEY, version INTEGER NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS skill_generation (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL)""",
        """INSERT OR IGNORE INTO skill_generation VALUES (1,0)""",
        """CREATE TABLE IF NOT EXISTS skill_events (
        id INTEGER PRIMARY KEY, slug TEXT NOT NULL, version INTEGER NOT NULL,
        action TEXT NOT NULL, timestamp TEXT NOT NULL)""",
    ),
    "model_router": (
        """CREATE TABLE IF NOT EXISTS model_profiles (
        identity TEXT PRIMARY KEY, profile TEXT NOT NULL, revision INTEGER NOT NULL,
        updated_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS model_profile_revisions (
        identity TEXT PRIMARY KEY, revision INTEGER NOT NULL)""",
    ),
    "model_router_alternates": (
        """CREATE TABLE IF NOT EXISTS model_profiles_llamacpp (
        identity TEXT PRIMARY KEY, profile TEXT NOT NULL, revision INTEGER NOT NULL,
        updated_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS model_profile_revisions_llamacpp (
        identity TEXT PRIMARY KEY, revision INTEGER NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS model_profiles_localai (
        identity TEXT PRIMARY KEY, profile TEXT NOT NULL, revision INTEGER NOT NULL,
        updated_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS model_profile_revisions_localai (
        identity TEXT PRIMARY KEY, revision INTEGER NOT NULL)""",
    ),
    "learning": (
        """CREATE TABLE IF NOT EXISTS learning_proposals (id TEXT PRIMARY KEY, kind TEXT NOT NULL, content TEXT NOT NULL, source TEXT NOT NULL, confidence REAL NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL, reviewed_at TEXT, review_note TEXT)""",
    ),
    "cognition_store": (
        """CREATE TABLE IF NOT EXISTS cognition_cases (
        id TEXT PRIMARY KEY, method TEXT NOT NULL, payload TEXT NOT NULL,
        report TEXT NOT NULL, links TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS cognition_forecasts (
        id TEXT PRIMARY KEY, cohort TEXT NOT NULL, event TEXT NOT NULL, probability REAL NOT NULL,
        assumption TEXT NOT NULL, outcome INTEGER, outcome_note TEXT, created_at TEXT NOT NULL,
        resolved_at TEXT)""",
    ),
    "advanced_memory": (
        """CREATE TABLE IF NOT EXISTS memory_metadata (
        memory_id TEXT PRIMARY KEY, layer TEXT NOT NULL, revision INTEGER NOT NULL,
        pinned INTEGER NOT NULL, review_after TEXT, updated_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS memory_links (
        left_id TEXT NOT NULL, right_id TEXT NOT NULL, relation TEXT NOT NULL,
        provenance TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(left_id,right_id,relation))""",
        """CREATE TABLE IF NOT EXISTS memory_usage (
        memory_id TEXT PRIMARY KEY, last_used TEXT NOT NULL, uses INTEGER NOT NULL)""",
        """CREATE TRIGGER IF NOT EXISTS memory_usage_cleanup AFTER DELETE ON memories
        BEGIN DELETE FROM memory_usage WHERE memory_id=OLD.id; END""",
        """CREATE TABLE IF NOT EXISTS memory_history (
        memory_id TEXT NOT NULL, revision INTEGER NOT NULL, content TEXT NOT NULL,
        digest TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(memory_id,revision))""",
        """CREATE TABLE IF NOT EXISTS memory_vectors (
        memory_id TEXT PRIMARY KEY, digest TEXT NOT NULL, model TEXT NOT NULL,
        vector TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS memory_entities (
        memory_id TEXT NOT NULL, name TEXT NOT NULL, provenance TEXT NOT NULL,
        PRIMARY KEY(memory_id,name))""",
        """CREATE TABLE IF NOT EXISTS memory_exports (
        memory_id TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(memory_id,digest))""",
        """CREATE TRIGGER IF NOT EXISTS memory_protected_delete BEFORE DELETE ON memories
        WHEN OLD.source LIKE 'learning:%' OR EXISTS(SELECT 1 FROM memory_metadata WHERE memory_id=OLD.id AND pinned=1)
        OR EXISTS(SELECT 1 FROM memory_exports WHERE memory_id=OLD.id)
        BEGIN SELECT RAISE(ABORT,'protected memory'); END""",
        """CREATE TRIGGER IF NOT EXISTS memory_protected_update BEFORE UPDATE OF content ON memories
        WHEN OLD.source LIKE 'learning:%' OR EXISTS(SELECT 1 FROM memory_metadata WHERE memory_id=OLD.id AND pinned=1)
        BEGIN SELECT RAISE(ABORT,'protected memory'); END""",
        """CREATE TRIGGER IF NOT EXISTS memory_vector_invalidate AFTER UPDATE OF content ON memories
        BEGIN DELETE FROM memory_vectors WHERE memory_id=OLD.id; END""",
        """CREATE TRIGGER IF NOT EXISTS memory_vector_archive_insert AFTER INSERT ON memory_metadata
        WHEN NEW.layer='archived' BEGIN DELETE FROM memory_vectors WHERE memory_id=NEW.memory_id; END""",
        """CREATE TRIGGER IF NOT EXISTS memory_vector_archive_update AFTER UPDATE OF layer ON memory_metadata
        WHEN NEW.layer='archived' BEGIN DELETE FROM memory_vectors WHERE memory_id=NEW.memory_id; END""",
        """CREATE TRIGGER IF NOT EXISTS memory_extended_cleanup AFTER DELETE ON memories BEGIN
        DELETE FROM memory_history WHERE memory_id=OLD.id;
        DELETE FROM memory_vectors WHERE memory_id=OLD.id;
        DELETE FROM memory_entities WHERE memory_id=OLD.id;
        END""",
        """CREATE TRIGGER IF NOT EXISTS advanced_memory_cleanup
        AFTER DELETE ON memories BEGIN
        DELETE FROM memory_metadata WHERE memory_id=OLD.id;
        DELETE FROM memory_links WHERE left_id=OLD.id OR right_id=OLD.id;
        END""",
    ),
    "knowledge_chunks": KNOWLEDGE_CHUNK_DDL,
    "knowledge_embedding_settings": KNOWLEDGE_EMBEDDING_DDL,
    "knowledge_lineage": KNOWLEDGE_LINEAGE_DDL,
    "knowledge_preference": KNOWLEDGE_PREFERENCE_DDL,
    "routed_memory": (
        """CREATE TABLE IF NOT EXISTS routed_memory_vectors (
        space TEXT NOT NULL, memory_id TEXT NOT NULL, digest TEXT NOT NULL,
        vector TEXT NOT NULL, PRIMARY KEY(space,memory_id))""",
        """CREATE TRIGGER IF NOT EXISTS routed_vector_delete AFTER DELETE ON memories
        BEGIN DELETE FROM routed_memory_vectors WHERE memory_id=OLD.id; END""",
        """CREATE TRIGGER IF NOT EXISTS routed_vector_revise AFTER UPDATE OF content ON memories
        BEGIN DELETE FROM routed_memory_vectors WHERE memory_id=OLD.id; END""",
        """CREATE TRIGGER IF NOT EXISTS routed_vector_archive_insert AFTER INSERT ON memory_metadata
        WHEN NEW.layer='archived' BEGIN DELETE FROM routed_memory_vectors WHERE memory_id=NEW.memory_id; END""",
        """CREATE TRIGGER IF NOT EXISTS routed_vector_archive_update AFTER UPDATE OF layer ON memory_metadata
        WHEN NEW.layer='archived' BEGIN DELETE FROM routed_memory_vectors WHERE memory_id=NEW.memory_id; END""",
    ),
}


def create_domain(db, domain):
    for statement in SCHEMA_OBJECTS[domain]:
        db.execute(statement)


def initialize_domain(db, domain):
    # Standalone stores remain usable with unversioned databases.
    if db.execute("SELECT 1 FROM sqlite_schema WHERE name='schema_version' AND type='table'").fetchone() is None:
        create_domain(db, domain)
        if domain in AUDIT_INDEXES:
            db.execute(AUDIT_INDEXES[domain])
