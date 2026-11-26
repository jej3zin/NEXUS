
import sqlite3
import uuid
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "database" / "nexus.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def init_knowledge_db():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS memory_relations (
                id TEXT PRIMARY KEY,
                source_memory_id TEXT NOT NULL,
                target_memory_id TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                description TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                UNIQUE (
                    source_memory_id,
                    target_memory_id,
                    relation_type
                )
            )
        """)


def create_relation(source_id, target_id, relation_type, description=None):
    if source_id == target_id:
        raise ValueError("A memory cannot relate to itself.")

    with connect() as db:
        for memory_id in (source_id, target_id):
            memory = db.execute("""
                SELECT id FROM memories
                WHERE id = ? AND status = 'active'
            """, (memory_id,)).fetchone()

            if memory is None:
                raise ValueError(f"Active memory not found: {memory_id}")

        relation_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()

        db.execute("""
            INSERT INTO memory_relations (
                id, source_memory_id, target_memory_id,
                relation_type, description, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, 'active', ?)
            ON CONFLICT (
                source_memory_id,
                target_memory_id,
                relation_type
            )
            DO UPDATE SET
                description = excluded.description,
                status = 'active'
        """, (
            relation_id,
            source_id,
            target_id,
            relation_type,
            description,
            created_at
        ))

        result = db.execute("""
            SELECT * FROM memory_relations
            WHERE source_memory_id = ?
              AND target_memory_id = ?
              AND relation_type = ?
        """, (source_id, target_id, relation_type)).fetchone()

        return dict(result)


def get_relations(memory_id):
    with connect() as db:
        rows = db.execute("""
            SELECT
                r.id,
                r.source_memory_id,
                r.target_memory_id,
                r.relation_type,
                r.description,
                r.created_at,
                CASE
                    WHEN r.source_memory_id = ?
                    THEN 'outgoing'
                    ELSE 'incoming'
                END AS direction,
                m.id AS related_memory_id,
                m.type AS related_memory_type,
                m.content AS related_memory_content
            FROM memory_relations r
            JOIN memories m ON m.id = CASE
                WHEN r.source_memory_id = ?
                THEN r.target_memory_id
                ELSE r.source_memory_id
            END
            WHERE (
                r.source_memory_id = ?
                OR r.target_memory_id = ?
            )
            AND r.status = 'active'
            AND m.status = 'active'
            ORDER BY r.created_at DESC
        """, (
            memory_id,
            memory_id,
            memory_id,
            memory_id
        )).fetchall()

        return [dict(row) for row in rows]


init_knowledge_db()
