"""Host-side update journal; independent of release data and candidate execution."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sqlite3
import stat

from nexus.local_update_policy import Candidate
from nexus.local_update_status import EVENTS, EVENT_TABLE, check_event_table


def _private(path, directory=False):
    meta = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(meta.st_mode) or meta.st_uid != os.getuid()
            or meta.st_mode & 0o077 or (not directory and meta.st_nlink != 1)):
        raise PermissionError("Unsafe update journal")


class UpdateJournal:
    def __init__(self, path: Path):
        self.path = Path(path).absolute()
        if self.path.parent.resolve(strict=True) != self.path.parent:
            raise PermissionError("Canonical journal directory required")
        _private(self.path.parent, True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(EVENT_TABLE)
            check_event_table(db)

    def _connect(self, readonly=False):
        _private(self.path.parent, True)
        _private(self.path)
        db = sqlite3.connect(self.path.as_uri() + ("?mode=ro" if readonly else "?mode=rw"),
                             uri=True, timeout=2)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
        except BaseException:
            db.close()
            raise
        return db

    def record(self, candidate: Candidate, event: str, actor: str):
        if not isinstance(candidate, Candidate) or event not in EVENTS or actor not in {"user", "nexus"}:
            raise ValueError("Invalid audit event")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            check_event_table(db)
            db.execute("INSERT INTO local_update_events(timestamp,actor,event,base_sha,head_sha) VALUES (?,?,?,?,?)",
                       (datetime.now(timezone.utc).isoformat(), actor, event,
                        candidate.base_sha, candidate.head_sha))

    def recent(self, limit: int = 200):
        now = datetime.now(timezone.utc)
        cutoff = (now - timedelta(days=7)).isoformat()
        with closing(self._connect(readonly=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            check_event_table(db)
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                "SELECT * FROM local_update_events WHERE julianday(timestamp) >= julianday(?) "
                "AND julianday(timestamp) <= julianday(?) ORDER BY id DESC LIMIT ?",
                (cutoff, now.isoformat(), max(1, min(limit, 1000))))]
