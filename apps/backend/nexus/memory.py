from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from uuid import uuid4

class MemoryStore:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY, content TEXT NOT NULL,
                source TEXT NOT NULL, created_at TEXT NOT NULL
            )""")

    def add(self, content: str, source: str = "user") -> dict:
        if not content.strip() or len(content) > 16000:
            raise ValueError("Invalid memory content")
        if not source.strip() or len(source) > 500:
            raise ValueError("Invalid memory source")
        item = {"id": str(uuid4()), "content": content, "source": source,
                "created_at": datetime.now(timezone.utc).isoformat()}
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO memories VALUES (:id,:content,:source,:created_at)", item)
        return item

    def search(self, query: str, limit: int = 20) -> list[dict]:
        if not query.strip() or len(query) > 500 or not 1 <= limit <= 100:
            raise ValueError("Invalid search")
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                """SELECT id,content,source,created_at FROM memories
                   WHERE instr(lower(content),lower(?)) > 0
                   ORDER BY created_at DESC,id LIMIT ?""", (query, limit))]

    def delete(self, memory_id: str) -> bool:
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute("DELETE FROM memories WHERE id=?", (memory_id,)).rowcount == 1

    def export(self, limit: int = 100, offset: int = 0) -> list[dict]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("Invalid pagination")
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                "SELECT * FROM memories ORDER BY created_at,id LIMIT ? OFFSET ?", (limit, offset))]
