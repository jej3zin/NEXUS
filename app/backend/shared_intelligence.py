"""Shared operational intelligence: agent registry, activity events and runtime context."""
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "database" / "nexus.db"

BUILTIN_AGENTS = [
    ("core", "Core", "Orquestração central"),
    ("archivist", "Archivist", "Memória e conhecimento"),
    ("planner", "Planner", "Planejamento e decomposição de objetivos"),
    ("researcher", "Researcher", "Pesquisa e coleta de contexto"),
    ("developer", "Developer", "Desenvolvimento e engenharia"),
    ("guardian", "Guardian", "Segurança e políticas"),
]


def now():
    return datetime.now(timezone.utc).isoformat()


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def init_shared_intelligence():
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS agents (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                role TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'idle',
                current_task TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS agent_events (
                id TEXT PRIMARY KEY,
                agent_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                summary TEXT NOT NULL,
                task_ref TEXT,
                payload_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY(agent_id) REFERENCES agents(id)
            );

            CREATE INDEX IF NOT EXISTS idx_agent_events_created
            ON agent_events(created_at DESC);

            CREATE INDEX IF NOT EXISTS idx_agent_events_agent
            ON agent_events(agent_id, created_at DESC);
        """)
        timestamp = now()
        for agent_id, name, role in BUILTIN_AGENTS:
            db.execute("""
                INSERT INTO agents (id, name, role, status, created_at, updated_at)
                VALUES (?, ?, ?, 'idle', ?, ?)
                ON CONFLICT(id) DO NOTHING
            """, (agent_id, name, role, timestamp, timestamp))


def register_agent(name: str, role: str, created_by: str | None = None):
    normalized = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not normalized or len(name) > 80 or len(role) > 240:
        raise ValueError("Nome ou função do agente inválidos.")
    timestamp = now()
    with connect() as db:
        existing = db.execute("SELECT * FROM agents WHERE id = ?", (normalized,)).fetchone()
        if existing:
            return dict(existing), False
        db.execute("""
            INSERT INTO agents
            (id, name, role, status, created_by, created_at, updated_at)
            VALUES (?, ?, ?, 'idle', ?, ?, ?)
        """, (normalized, name.strip(), role.strip(), created_by, timestamp, timestamp))
        row = db.execute("SELECT * FROM agents WHERE id = ?", (normalized,)).fetchone()
    record_event(normalized, "created", f"Agente {name.strip()} foi criado.", payload={"created_by": created_by} if created_by else {})
    return dict(row), True


def record_event(agent_id: str, event_type: str, summary: str,
                 task_ref: str | None = None, payload: dict | None = None):
    allowed = {"started", "progress", "learned", "completed", "failed", "created", "note"}
    if event_type not in allowed:
        raise ValueError("Tipo de evento não permitido.")
    if not isinstance(summary, str) or not summary.strip() or len(summary) > 2000:
        raise ValueError("Resumo do evento inválido.")
    if task_ref is not None and (not isinstance(task_ref, str) or len(task_ref) > 160):
        raise ValueError("Referência de tarefa inválida.")
    payload = payload or {}
    if not isinstance(payload, dict) or len(json.dumps(payload, ensure_ascii=False)) > 8000:
        raise ValueError("Payload do evento inválido.")

    timestamp = now()
    event_id = str(uuid.uuid4())
    with connect() as db:
        agent = db.execute("SELECT id FROM agents WHERE id = ?", (agent_id,)).fetchone()
        if agent is None:
            raise ValueError("Agente não encontrado.")
        if event_type in {"started", "progress"}:
            db.execute("""
                UPDATE agents SET status = 'working', current_task = ?, updated_at = ?
                WHERE id = ?
            """, (task_ref or summary, timestamp, agent_id))
        elif event_type in {"completed", "failed"}:
            db.execute("""
                UPDATE agents SET status = 'idle', current_task = NULL, updated_at = ?
                WHERE id = ?
            """, (timestamp, agent_id))
        else:
            db.execute("UPDATE agents SET updated_at = ? WHERE id = ?", (timestamp, agent_id))

        db.execute("""
            INSERT INTO agent_events
            (id, agent_id, event_type, summary, task_ref, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (event_id, agent_id, event_type, summary.strip(), task_ref,
              json.dumps(payload, ensure_ascii=False), timestamp))
        row = db.execute("""
            SELECT e.*, a.name AS agent_name, a.role AS agent_role
            FROM agent_events e JOIN agents a ON a.id = e.agent_id
            WHERE e.id = ?
        """, (event_id,)).fetchone()
    return dict(row)


def list_agents():
    with connect() as db:
        rows = db.execute("""
            SELECT a.*,
                (SELECT e.event_type FROM agent_events e
                 WHERE e.agent_id = a.id ORDER BY e.created_at DESC LIMIT 1) AS last_event_type,
                (SELECT e.summary FROM agent_events e
                 WHERE e.agent_id = a.id ORDER BY e.created_at DESC LIMIT 1) AS last_event_summary,
                (SELECT e.created_at FROM agent_events e
                 WHERE e.agent_id = a.id ORDER BY e.created_at DESC LIMIT 1) AS last_event_at
            FROM agents a ORDER BY a.created_at, a.name
        """).fetchall()
    return [dict(row) for row in rows]


def list_events(limit: int = 50, agent_id: str | None = None):
    with connect() as db:
        if agent_id:
            rows = db.execute("""
                SELECT e.*, a.name AS agent_name, a.role AS agent_role
                FROM agent_events e JOIN agents a ON a.id = e.agent_id
                WHERE e.agent_id = ? ORDER BY e.created_at DESC LIMIT ?
            """, (agent_id, limit)).fetchall()
        else:
            rows = db.execute("""
                SELECT e.*, a.name AS agent_name, a.role AS agent_role
                FROM agent_events e JOIN agents a ON a.id = e.agent_id
                ORDER BY e.created_at DESC LIMIT ?
            """, (limit,)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        try:
            item["payload"] = json.loads(item.pop("payload_json"))
        except (ValueError, TypeError):
            item["payload"] = {}
        result.append(item)
    return result


def runtime_context() -> str:
    agents = list_agents()
    events = list_events(limit=12)
    working = [agent for agent in agents if agent["status"] == "working"]
    lines = [
        f"Agentes registrados: {len(agents)}.",
        f"Agentes marcados como trabalhando: {len(working)}.",
    ]
    for agent in agents:
        activity = agent.get("current_task") or agent.get("last_event_summary") or "sem atividade registrada"
        lines.append(f"- {agent['name']} ({agent['role']}): {agent['status']}; atividade: {activity}.")
    if events:
        lines.append("Eventos operacionais recentes:")
        for event in events:
            lines.append(f"- {event['agent_name']}: {event['event_type']} — {event['summary']}")
    return "\n".join(lines)


init_shared_intelligence()
