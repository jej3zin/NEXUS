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
            db.execute("CREATE TABLE IF NOT EXISTS developer_review_refs (record_id TEXT PRIMARY KEY REFERENCES developer_records(id), workspace TEXT NOT NULL, base_sha TEXT NOT NULL, head_sha TEXT NOT NULL)")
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
            return json.dumps({"version":1,"records":[dict(r) for r in db.execute("SELECT * FROM developer_records")],"events":[dict(r) for r in db.execute("SELECT * FROM developer_events")],"review_refs":[dict(r) for r in db.execute("SELECT * FROM developer_review_refs")]},ensure_ascii=False)

    def change(self, key, action, note, confirmed=False):
        if not isinstance(note, str) or len(note)>16000:
            raise ValueError("Invalid note")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM developer_records WHERE id=?", (key,)).fetchone()
            if row is None:
                raise ValueError("Unknown record")
            state = row["state"]
            if action == "comment" and note.strip():
                target = state
            elif action == "open" and state == "draft":
                target = "open"
            elif action == "request_changes" and row["kind"] == "review" and state == "open":
                target = "changes_requested"
            elif action == "reopen" and state == "changes_requested":
                target = "open"
            elif action == "approve" and row["kind"] == "review" and state == "open" and confirmed is True:
                if db.execute("SELECT 1 FROM developer_review_refs WHERE record_id=?", (key,)).fetchone() is None:
                    raise ValueError("Review must be bound to commits")
                target = "approved"
            elif action == "close" and row["kind"] == "issue" and state == "open" and confirmed is True:
                target = "closed"
            else:
                raise ValueError("Invalid transition or missing confirmation")
            db.execute("UPDATE developer_records SET state=? WHERE id=?", (target,key))
            db.execute("INSERT INTO developer_events VALUES (?,?,?,?)", (str(uuid4()),key,json.dumps({"action":action,"before":state,"after":target,"note":note},ensure_ascii=False),self.now()))
            return {"id":key,"state":target}

    def history(self, key):
        with closing(self.connect()) as db:
            return [dict(r) for r in db.execute("SELECT * FROM developer_events WHERE record_id=? ORDER BY created_at,id",(key,))]

    def bind_review(self, key, workspace, base_sha, head_sha):
        import re
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", workspace) or not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (base_sha, head_sha)) or base_sha == head_sha:
            raise ValueError("Invalid review references")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT kind,state FROM developer_records WHERE id=?", (key,)).fetchone()
            if row is None or row["kind"] != "review" or row["state"] not in {"draft", "open", "changes_requested"}:
                raise ValueError("Review cannot be rebound")
            db.execute("INSERT INTO developer_review_refs VALUES (?,?,?,?) ON CONFLICT(record_id) DO UPDATE SET workspace=excluded.workspace,base_sha=excluded.base_sha,head_sha=excluded.head_sha", (key,workspace,base_sha,head_sha))
            db.execute("INSERT INTO developer_events VALUES (?,?,?,?)", (str(uuid4()),key,json.dumps({"action":"bind","workspace":workspace,"base":base_sha,"head":head_sha}),self.now()))

    def approved_review(self, key):
        with closing(self.connect()) as db:
            row = db.execute("SELECT r.workspace,r.base_sha,r.head_sha FROM developer_review_refs r JOIN developer_records d ON d.id=r.record_id WHERE d.id=? AND d.state='approved'", (key,)).fetchone()
            if row is None:
                raise PermissionError("No approved review")
            return dict(row)
