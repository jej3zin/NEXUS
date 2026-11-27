"""Persistent task queue and lease management for NEXUS agents."""
import json
import sqlite3
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "database" / "nexus.db"
LEASE_SECONDS = 120
TASK_TYPES = {"manual", "archivist_analysis"}


def _now():
    return datetime.now(timezone.utc)


def _iso(value=None):
    return (value or _now()).isoformat()


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def init_lifecycle():
    with _connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS agent_tasks(
            id TEXT PRIMARY KEY, agent_id TEXT NOT NULL, title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '', task_type TEXT NOT NULL DEFAULT 'manual',
            status TEXT NOT NULL DEFAULT 'queued', priority INTEGER NOT NULL DEFAULT 3,
            dependencies_json TEXT NOT NULL DEFAULT '[]', created_by TEXT,
            created_at TEXT NOT NULL, started_at TEXT, updated_at TEXT NOT NULL,
            completed_at TEXT, lease_until TEXT, result TEXT, error TEXT,
            FOREIGN KEY(agent_id) REFERENCES agents(id))""")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(agent_tasks)")}
        if "task_type" not in columns:
            db.execute("ALTER TABLE agent_tasks ADD COLUMN task_type TEXT NOT NULL DEFAULT 'manual'")
        db.execute("CREATE INDEX IF NOT EXISTS idx_agent_tasks_status ON agent_tasks(status, priority, created_at)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_agent_tasks_agent ON agent_tasks(agent_id, updated_at DESC)")


def recover_interrupted_tasks():
    now = _now()
    recovered = []
    with _connect() as db:
        rows = db.execute(
            "SELECT * FROM agent_tasks WHERE status='working' AND (lease_until IS NULL OR lease_until < ?)",
            (_iso(now),)
        ).fetchall()
        for row in rows:
            db.execute(
                "UPDATE agent_tasks SET status='interrupted', updated_at=?, lease_until=NULL, error=? WHERE id=?",
                (_iso(now), "Execução interrompida ou heartbeat expirado.", row["id"])
            )
            db.execute(
                "UPDATE agents SET status='idle', current_task=NULL, updated_at=? WHERE id=?",
                (_iso(now), row["agent_id"])
            )
            recovered.append(row["id"])
    return recovered


def create_task(agent_id, title, description="", priority=3, dependencies=None, created_by=None, task_type="manual"):
    if not isinstance(title, str):
        raise ValueError("Título inválido.")
    title = title.strip()
    if not title or len(title) > 240 or not isinstance(description, str) or len(description) > 4000:
        raise ValueError("Título ou descrição inválidos.")
    if not isinstance(priority, int) or not 1 <= priority <= 5:
        raise ValueError("Prioridade deve estar entre 1 e 5.")
    if task_type not in TASK_TYPES:
        raise ValueError("Tipo de tarefa não autorizado.")
    if task_type == "archivist_analysis" and agent_id != "archivist":
        raise ValueError("A análise de memória pertence ao Archivist.")
    deps = dependencies or []
    if not isinstance(deps, list) or len(deps) > 30 or any(not isinstance(x, str) or len(x) > 80 for x in deps):
        raise ValueError("Dependências inválidas.")
    task_id, stamp = str(uuid.uuid4()), _iso()
    with _connect() as db:
        if not db.execute("SELECT 1 FROM agents WHERE id=?", (agent_id,)).fetchone():
            raise ValueError("Agente não encontrado.")
        for dep in deps:
            if dep == task_id or not db.execute("SELECT 1 FROM agent_tasks WHERE id=?", (dep,)).fetchone():
                raise ValueError("Dependência não encontrada ou inválida.")
        db.execute("""INSERT INTO agent_tasks
            (id, agent_id, title, description, task_type, status, priority,
             dependencies_json, created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?, ?)""",
            (task_id, agent_id, title, description, task_type, priority,
             json.dumps(deps), created_by, stamp, stamp))
        return dict(db.execute("SELECT * FROM agent_tasks WHERE id=?", (task_id,)).fetchone())


def list_tasks(agent_id=None, limit=100):
    with _connect() as db:
        if agent_id:
            rows = db.execute("SELECT * FROM agent_tasks WHERE agent_id=? ORDER BY created_at DESC LIMIT=?", (agent_id, limit)).fetchall()
        else:
            rows = db.execute("SELECT * FROM agent_tasks ORDER BY created_at DESC LIMIT=?", (limit,)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["dependencies"] = json.loads(item.pop("dependencies_json"))
        result.append(item)
    return result


def _claim_row(db, row):
    deps = json.loads(row["dependencies_json"])
    if deps:
        marks = ",".join("?" for _ in deps)
        pending = db.execute(
            f"SELECT COUNT(*) FROM agent_tasks WHERE id IN ({marks}) AND status!='completed'", deps
        ).fetchone()[0]
        if pending:
            return None
    stamp = _now()
    lease = _iso(stamp + timedelta(seconds=LEASE_SECONDS))
    changed = db.execute(
        "UPDATE agent_tasks SET status='working', started_at=COALESCE(started_at,?), updated_at=?, lease_until=?, error=NULL WHERE id=? AND status IN ('queued','interrupted')",
        (_iso(stamp), _iso(stamp), lease, row["id"])
    ).rowcount
    if not changed:
        return None
    db.execute("UPDATE agents SET status='working', current_task=?, updated_at=? WHERE id=?",
               (row["title"], _iso(stamp), row["agent_id"]))
    return dict(db.execute("SELECT * FROM agent_tasks WHERE id=?", (row["id"],)).fetchone())


def claim_task(agent_id, task_id):
    with _connect() as db:
        row = db.execute("SELECT * FROM agent_tasks WHERE id=? AND agent_id=?", (task_id, agent_id)).fetchone()
        if not row:
            raise ValueError("Tarefa não encontrada para este agente.")
        if row["status"] not in {"queued", "interrupted"}:
            raise ValueError("Tarefa não está disponível para execução.")
        claimed = _claim_row(db, row)
        if claimed is None:
            raise ValueError("Tarefa possui dependências pendentes ou já foi reivindicada.")
        return claimed


def claim_next_task(agent_id, task_type):
    if task_type not in TASK_TYPES or task_type == "manual":
        return None
    with _connect() as db:
        rows = db.execute(
            "SELECT * FROM agent_tasks WHERE agent_id=? AND task_type=? AND status IN ('queued','interrupted') ORDER BY priority ASC, created_at ASC LIMIT 20",
            (agent_id, task_type)
        ).fetchall()
        for row in rows:
            claimed = _claim_row(db, row)
            if claimed:
                return claimed
    return None


def heartbeat(task_id):
    stamp = _now()
    lease = _iso(stamp + timedelta(seconds=LEASE_SECONDS))
    with _connect() as db:
        changed = db.execute(
            "UPDATE agent_tasks SET updated_at=?, lease_until=? WHERE id=? AND status='working'",
            (_iso(stamp), lease, task_id)
        ).rowcount
        if not changed:
            raise ValueError("Tarefa não está em execução.")
    return {"task_id": task_id, "lease_until": lease}


def update_task_status(task_id, status, result=None, error=None):
    allowed = {"waiting", "completed", "failed", "cancelled", "queued"}
    if status not in allowed:
        raise ValueError("Estado final inválido.")
    stamp = _iso()
    with _connect() as db:
        row = db.execute("SELECT agent_id FROM agent_tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            raise ValueError("Tarefa não encontrada.")
        db.execute(
            "UPDATE agent_tasks SET status=?, updated_at=?, completed_at=?, lease_until=NULL, result=?, error=? WHERE id=?",
            (status, stamp, stamp if status in {"completed", "failed", "cancelled"} else None, result, error, task_id)
        )
        active = db.execute(
            "SELECT title,status FROM agent_tasks WHERE agent_id=? AND status IN ('working','waiting') ORDER BY updated_at DESC LIMIT 1",
            (row["agent_id"],)
        ).fetchone()
        agent_status = "working" if active and active["status"] == "working" else "waiting" if active else "idle"
        db.execute("UPDATE agents SET status=?, current_task=?, updated_at=? WHERE id=?",
                   (agent_status, active["title"] if active else None, stamp, row["agent_id"]))
        return dict(db.execute("SELECT * FROM agent_tasks WHERE id=?", (task_id,)).fetchone())


init_lifecycle()
