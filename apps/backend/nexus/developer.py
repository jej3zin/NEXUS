"""Offline developer records. No external execution or network access."""
from contextlib import closing
import sqlite3
import json
from uuid import uuid4
from datetime import datetime, timezone

class DeveloperStore:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS developer_records (id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS developer_events (id TEXT PRIMARY KEY, record_id TEXT NOT NULL REFERENCES developer_records(id), event TEXT NOT NULL, created_at TEXT NOT NULL)")

    def connect(self):
        db = sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw", uri=True)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    def create(self, kind, title, body):
        if kind not in {"issue", "review", "release"} or not title.strip() or len(title)>200 or len(body)>16000:
            raise ValueError("Invalid developer record")
        key = str(uuid4())
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO developer_records VALUES (?,?,?,?,?,?)", (key,kind,title,body,"draft",self.now()))
            db.execute("INSERT INTO developer_events VALUES (?,?,?,?)",(str(uuid4()),key,"created",self.now()))
        return key

    def list(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("SELECT * FROM developer_records ORDER BY created_at DESC LIMIT 100")]

    def export(self):
        with closing(self.connect()) as db:
            return json.dumps({"version":1,"records":[dict(r) for r in db.execute("SELECT * FROM developer_records")],"events":[dict(r) for r in db.execute("SELECT * FROM developer_events")]},ensure_ascii=False)
