from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from uuid import UUID, uuid4
from nexus.schema_objects import initialize_domain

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
            initialize_domain(db, "memory")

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

    def sync_markdown(self, directory: Path, *, check=lambda: None) -> int:
        """Export a stable SQLite read snapshot in bounded batches, never overwrite.

        The operation is explicit; its total work scales with the number of
        memories. Completed notes survive interruption and retries skip them.
        """
        import os

        check()
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        count = 0
        try:
            info = os.fstat(directory_fd)
            if info.st_uid != os.getuid() or info.st_mode & 0o022:
                raise ValueError("Unsafe vault directory")
            with closing(sqlite3.connect(self.path)) as db, db:
                db.row_factory = sqlite3.Row
                cursor = db.execute("SELECT id,content FROM memories ORDER BY created_at,id")
                while batch := cursor.fetchmany(100):
                    for item in batch:
                        check()
                        memory_id = item["id"]
                        if str(UUID(memory_id)) != memory_id:
                            raise ValueError("Invalid memory identifier")
                        name = memory_id + ".md"
                        try:
                            os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                        except FileNotFoundError:
                            pass
                        else:
                            continue
                        raw = ("# Memory " + memory_id + "\n\n" + item["content"]).encode("utf-8")
                        temporary = ".nexus-export-" + uuid4().hex
                        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                     0o600, dir_fd=directory_fd)
                        try:
                            with os.fdopen(fd, "wb") as handle:
                                handle.write(raw)
                                handle.flush()
                                os.fsync(handle.fileno())
                            check()
                            try:
                                # Atomic publication without replacing a concurrent note.
                                os.link(temporary, name, src_dir_fd=directory_fd,
                                        dst_dir_fd=directory_fd, follow_symlinks=False)
                            except FileExistsError:
                                continue
                            count += 1
                        finally:
                            os.unlink(temporary, dir_fd=directory_fd)
                        os.fsync(directory_fd)
                check()
        finally:
            os.close(directory_fd)
        return count
