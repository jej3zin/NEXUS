from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from uuid import uuid4

def active_clause(db):
    # Standalone legacy stores may not have the additive tables yet.
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_metadata'").fetchone():
        return "NOT EXISTS (SELECT 1 FROM memory_metadata a WHERE a.memory_id=memories.id AND a.layer='archived')"
    return "1=1"


class MemoryStore:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY, content TEXT NOT NULL,
                source TEXT NOT NULL, created_at TEXT NOT NULL
            )""")

    def search_terms(self, query: str, limit: int = 20) -> list[dict]:
        if not query.strip() or len(query) > 500 or not 1 <= limit <= 100:
            raise ValueError("Invalid search")
        # Derived index rebuilt transactionally on demand; no raw FTS syntax.
        terms = " AND ".join('"' + word.replace('"', '""') + '"' for word in query.split())
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("CREATE VIRTUAL TABLE temp.memory_fts USING fts5(id UNINDEXED, content)")
            db.execute("INSERT INTO temp.memory_fts SELECT id,content FROM memories WHERE "+active_clause(db))
            return [dict(row) for row in db.execute(
                "SELECT m.* FROM memory_fts f JOIN memories m ON m.id=f.id WHERE memory_fts MATCH ? ORDER BY bm25(memory_fts),m.id LIMIT ?", (terms, limit))]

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
                   WHERE instr(lower(content),lower(?)) > 0 AND """+active_clause(db)+"""
                   ORDER BY created_at DESC,id LIMIT ?""", (query, limit))]

    def delete(self, memory_id: str) -> bool:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            try:
                return db.execute("DELETE FROM memories WHERE id=?", (memory_id,)).rowcount == 1
            except sqlite3.IntegrityError as error:
                if str(error)=="protected memory":
                    raise PermissionError("Protected memory or tracked export") from error
                raise

    def export(self, limit: int = 100, offset: int = 0, *, active_only: bool = False) -> list[dict]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("Invalid pagination")
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                "SELECT * FROM memories WHERE "+(active_clause(db) if active_only else "1=1")+" ORDER BY created_at,id LIMIT ? OFFSET ?", (limit, offset))]

    def sync_markdown(self, directory: Path) -> int:
        # Explicit export only, never overwrite externally edited notes.
        import os
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if directory.is_symlink() or directory.stat().st_uid != os.getuid():
            raise ValueError("Unsafe vault directory")
        count = 0
        for item in self.export(100):
            path = directory / (item["id"] + ".md")
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            except FileExistsError:
                continue
            with os.fdopen(fd,"w") as f:
                f.write("# Memory " + item["id"] + "\n\n" + item["content"])
            count += 1
        return count
