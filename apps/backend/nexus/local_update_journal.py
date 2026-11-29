"""Host-side update journal; never mount its database in candidate sandbox."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3

from nexus.local_update_policy import Candidate

EVENTS = frozenset({"discovered", "approved", "validation_started", "validation_failed",
                    "validation_passed", "backup_created", "deployed", "rolled_back",
                    "blocked", "cancelled"})


class UpdateJournal:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS local_update_events (
                id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, actor TEXT NOT NULL,
                event TEXT NOT NULL, base_sha TEXT NOT NULL, head_sha TEXT NOT NULL)""")

    def record(self, candidate: Candidate, event: str, actor: str):
        if event not in EVENTS or actor not in {"user", "nexus"}:
            raise ValueError("Invalid audit event")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO local_update_events(timestamp,actor,event,base_sha,head_sha) VALUES (?,?,?,?,?)",
                       (datetime.now(timezone.utc).isoformat(), actor, event,
                        candidate.base_sha, candidate.head_sha))

    def recent(self, limit: int = 200):
        cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                "SELECT * FROM local_update_events WHERE timestamp >= ? ORDER BY id DESC LIMIT ?",
                (cutoff, max(1, min(limit, 1000))))]
