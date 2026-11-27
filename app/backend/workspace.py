"""Workspace projects and pages backed by SQLite, with optional memory references."""
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "database" / "nexus.db"


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def init_workspace():
    with _connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS workspace_projects(
            id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active', priority INTEGER NOT NULL DEFAULT 3,
            due_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS workspace_pages(
            id TEXT PRIMARY KEY, project_id TEXT, title TEXT NOT NULL, content TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '[]', memory_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            FOREIGN KEY(project_id) REFERENCES workspace_projects(id) ON DELETE SET NULL
        )""")
        columns = {row[1] for row in db.execute("PRAGMA table_info(workspace_pages)")}
        if "memory_id" not in columns:
            db.execute("ALTER TABLE workspace_pages ADD COLUMN memory_id TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS idx_workspace_projects_due ON workspace_projects(status,due_at)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_workspace_pages_project ON workspace_pages(project_id,updated_at DESC)")


def create_project(title, description="", priority=3, due_at=None):
    now = datetime.now(timezone.utc).isoformat()
    project_id = str(uuid.uuid4())
    with _connect() as db:
        db.execute("INSERT INTO workspace_projects(id,title,description,priority,due_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                   (project_id,title.strip(),description[:4000],priority,due_at,now,now))
    return get_project(project_id)


def list_projects():
    with _connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM workspace_projects ORDER BY priority ASC, COALESCE(due_at,'9999') ASC, updated_at DESC")]


def get_project(project_id):
    with _connect() as db:
        row = db.execute("SELECT * FROM workspace_projects WHERE id=?", (project_id,)).fetchone()
    return dict(row) if row else None


def create_page(title, content="", project_id=None, tags=None):
    now = datetime.now(timezone.utc).isoformat()
    page_id = str(uuid.uuid4())
    with _connect() as db:
        if project_id and not db.execute("SELECT 1 FROM workspace_projects WHERE id=?", (project_id,)).fetchone():
            raise ValueError("Projeto não encontrado")
        db.execute("INSERT INTO workspace_pages(id,project_id,title,content,tags,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                   (page_id,project_id,title.strip(),content[:100000],__import__("json").dumps(tags or []),now,now))
    return get_page(page_id)


def list_pages(project_id=None):
    with _connect() as db:
        if project_id:
            rows = db.execute("SELECT * FROM workspace_pages WHERE project_id=? ORDER BY updated_at DESC", (project_id,))
        else:
            rows = db.execute("SELECT * FROM workspace_pages ORDER BY updated_at DESC")
        return [dict(row) for row in rows]


def get_page(page_id):
    with _connect() as db:
        row = db.execute("SELECT * FROM workspace_pages WHERE id=?", (page_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    import json
    item["tags"] = json.loads(item["tags"])
    return item


def update_page(page_id, title, content, project_id=None, tags=None):
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as db:
        if project_id and not db.execute("SELECT 1 FROM workspace_projects WHERE id=?", (project_id,)).fetchone():
            raise ValueError("Projeto não encontrado")
        cursor = db.execute("UPDATE workspace_pages SET title=?,content=?,project_id=?,tags=?,updated_at=? WHERE id=?",
                            (title.strip(),content[:100000],project_id,__import__("json").dumps(tags or []),now,page_id))
    return get_page(page_id) if cursor.rowcount else None


def search_workspace(query, limit=30):
    needle = "%" + query.strip()[:200] + "%"
    with _connect() as db:
        pages = [dict(row) for row in db.execute(
            "SELECT id,title,content,project_id,updated_at FROM workspace_pages WHERE title LIKE ? OR content LIKE ? ORDER BY updated_at DESC LIMIT ?",
            (needle,needle,limit))]
        projects = [dict(row) for row in db.execute(
            "SELECT id,title,description,priority,due_at FROM workspace_projects WHERE title LIKE ? OR description LIKE ? ORDER BY priority,due_at LIMIT ?",
            (needle,needle,limit))]
    return {"pages":pages,"projects":projects}


def set_page_memory(page_id, memory_id):
    with _connect() as db:
        cursor = db.execute("UPDATE workspace_pages SET memory_id=? WHERE id=?", (memory_id,page_id))
    return cursor.rowcount > 0
