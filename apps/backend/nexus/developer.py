"""Offline developer records. No external execution or network access."""
from contextlib import closing
import sqlite3
import hashlib
import re
from nexus.schema_objects import initialize_domain
import json
from uuid import uuid4, uuid5, NAMESPACE_URL
from datetime import datetime, timezone

class DeveloperStore:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db, db:
            initialize_domain(db, "developer")
            initialize_domain(db, "developer_runs")

    def connect(self):
        db = sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw", uri=True)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    def create(self, kind, title, body):
        with closing(self.connect()) as db, db:
            return self.create_in(db, kind, title, body)

    @classmethod
    def create_in(cls, db, kind, title, body):
        """Caller owns the SQLite transaction and admission."""
        if kind not in {"issue", "review", "release"} or not title.strip() or len(title)>200 or len(body)>16000:
            raise ValueError("Invalid developer record")
        key = str(uuid4())
        db.execute("INSERT INTO developer_records VALUES (?,?,?,?,?,?)", (key,kind,title,body,"draft",cls.now()))
        db.execute("INSERT INTO developer_events VALUES (?,?,?,?)",(str(uuid4()),key,"created",cls.now()))
        return key

    def list(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("SELECT * FROM developer_records ORDER BY created_at DESC LIMIT 100")]

    def export(self):
        with closing(self.connect()) as db:
            return json.dumps({"version":1,"records":[dict(r) for r in db.execute("SELECT * FROM developer_records")],"events":[dict(r) for r in db.execute("SELECT * FROM developer_events ORDER BY rowid")],"review_refs":[dict(r) for r in db.execute("SELECT * FROM developer_review_refs")]},ensure_ascii=False)

    def change(self, key, action, note, confirmed=False):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return self.change_in(db, key, action, note, confirmed=confirmed)

    @classmethod
    def change_in(cls, db, key, action, note, *, confirmed=False, expected_state=None):
        """Caller owns the transaction; expected state is checked inside it."""
        if not isinstance(note, str) or len(note)>16000:
            raise ValueError("Invalid note")
        row = db.execute("SELECT * FROM developer_records WHERE id=?", (key,)).fetchone()
        if row is None:
            raise ValueError("Unknown record")
        state = row["state"]
        if expected_state is not None and state != expected_state:
            raise ValueError("Stale developer record state")
        if action == "comment" and note.strip():
            target = state
        elif action == "open" and state == "draft":
            target = "open"
        elif action == "request_changes" and row["kind"] == "review" and state == "open":
            target = "changes_requested"
        elif action == "reopen" and (state == "changes_requested" or (row["kind"] == "issue" and state == "closed")):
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
        db.execute("INSERT INTO developer_events VALUES (?,?,?,?)", (str(uuid4()),key,json.dumps({"action":action,"before":state,"after":target,"note":note},ensure_ascii=False),cls.now()))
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

    def approve_bound_review(self, key, workspace, base, head, note):
        """Compare the reviewed refs and approve within the same write transaction."""
        if not isinstance(note, str) or len(note) > 16000:
            raise ValueError("Invalid approval note")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT d.kind,d.state,r.workspace,r.base_sha,r.head_sha "
                "FROM developer_records d JOIN developer_review_refs r ON r.record_id=d.id WHERE d.id=?",
                (key,)).fetchone()
            if row is None or tuple(row) != ("review", "open", workspace, base, head):
                raise PermissionError("Reviewed references or state changed")
            db.execute("UPDATE developer_records SET state='approved' WHERE id=?", (key,))
            db.execute("INSERT INTO developer_events VALUES (?,?,?,?)",
                       (str(uuid4()), key, json.dumps({"action":"approve", "before":"open",
                                                     "after":"approved", "note":note,
                                                     "base_sha":base, "head_sha":head}), self.now()))
        return {"id": key, "state": "approved"}

    def approved_review(self, key):
        with closing(self.connect()) as db:
            row = db.execute("SELECT r.workspace,r.base_sha,r.head_sha FROM developer_review_refs r JOIN developer_records d ON d.id=r.record_id WHERE d.id=? AND d.state='approved'", (key,)).fetchone()
            if row is None:
                raise PermissionError("No approved review")
            return dict(row)

    def restore(self, backup):
        """Restore into an empty Developer store only; never restore approval authority."""
        if not isinstance(backup, str) or len(backup.encode("utf-8")) > 8_388_608:
            raise ValueError("Backup too large")
        data = json.loads(backup)
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError("Unsupported backup")
        records, events, refs = (data.get(k, []) for k in ("records","events","review_refs"))
        if not all(isinstance(v,list) for v in (records,events,refs)) or len(records)>10000 or len(events)>50000 or len(refs)>10000:
            raise ValueError("Invalid backup")
        import re
        def ident(value):
            return isinstance(value,str) and str(__import__("uuid").UUID(value)) == value
        def bounded(value, size):
            return isinstance(value,str) and len(value)<=size
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM developer_records LIMIT 1").fetchone():
                raise ValueError("Restore requires an empty Developer profile")
            for row in records:
                if not ident(row["id"]) or row["kind"] not in {"issue","review","release"} or row["state"] not in {"draft","open","changes_requested","approved","closed"} or not bounded(row["title"],200) or not bounded(row["body"],16000) or not bounded(row["created_at"],64):
                    raise ValueError("Invalid record")
                state = "open" if row["state"] == "approved" else row["state"]
                db.execute("INSERT INTO developer_records VALUES (?,?,?,?,?,?)",(row["id"],row["kind"],row["title"],row["body"],state,row["created_at"]))
            for row in events:
                if not ident(row["id"]) or not ident(row["record_id"]) or not bounded(row["event"],20000) or not bounded(row["created_at"],64):
                    raise ValueError("Invalid event")
                db.execute("INSERT INTO developer_events VALUES (?,?,?,?)",(row["id"],row["record_id"],row["event"],row["created_at"]))
            for row in refs:
                if not ident(row["record_id"]) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", row["workspace"]) or not all(re.fullmatch(r"[0-9a-f]{40}", row[k]) for k in ("base_sha","head_sha")):
                    raise ValueError("Invalid review reference")
                if not db.execute("SELECT 1 FROM developer_records WHERE id=? AND kind='review'", (row["record_id"],)).fetchone():
                    raise ValueError("Invalid review record")
                db.execute("INSERT INTO developer_review_refs VALUES (?,?,?,?)",(row["record_id"],row["workspace"],row["base_sha"],row["head_sha"]))
            for row in records:
                db.execute("INSERT INTO developer_events VALUES (?,?,?,?)",(str(uuid4()),row["id"],"restored; approvals require renewed confirmation",self.now()))
        return len(records)


    def begin_test_run(self, workspace, commit_sha):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", workspace) or not re.fullmatch(r"[0-9a-f]{40}", commit_sha):
            raise ValueError("Invalid run identity")
        key = str(uuid4())
        manifest = json.dumps({"version": 1, "task": "python-tests",
                               "argv": ["/usr/bin/python", "-m", "unittest", "discover"],
                               "network": "disabled", "workspace": "read-only",
                               "timeout_seconds": 60}, sort_keys=True)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            # A crashed run remains visibly unfinished; never infer success.
            if db.execute("SELECT COUNT(*) FROM developer_runs").fetchone()[0] >= 100:
                raise RuntimeError("Developer run history capacity reached")
            db.execute("INSERT INTO developer_runs VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (key, workspace, commit_sha, manifest, "running", self.now(), None, None, None, None))
        return key

    def finish_test_run(self, key, state, duration_ms, exit_code=None, log=None):
        if state not in {"passed", "failed", "interrupted", "source_changed"} or type(duration_ms) is not int or duration_ms < 0:
            raise ValueError("Invalid run result")
        if state in {"passed", "failed"}:
            if type(exit_code) is not int or (exit_code == 0) != (state == "passed") or not isinstance(log, str):
                raise ValueError("Inconsistent run result")
        elif exit_code is not None or log is not None:
            raise ValueError("Interrupted runs cannot certify output")
        if log is not None:
            raw = log.encode("utf-8")
            if len(raw) > 1048576:
                raise ValueError("Run log too large")
            digest = hashlib.sha256(raw).hexdigest()
        else:
            digest = None
        with closing(self.connect()) as db, db:
            cursor = db.execute(
                "UPDATE developer_runs SET state=?,duration_ms=?,exit_code=?,log=?,log_sha256=? WHERE id=? AND state='running'",
                (state,duration_ms,exit_code,log,digest,key))
            if cursor.rowcount != 1:
                raise ValueError("Unknown or completed run")

    def runs(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT id,workspace,commit_sha,manifest,state,started_at,duration_ms,exit_code,log_sha256 "
                "FROM developer_runs ORDER BY started_at DESC,id DESC LIMIT 100")]

    def run_detail(self, key):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM developer_runs WHERE id=?", (key,)).fetchone()
            if row is None:
                raise ValueError("Unknown run")
            return dict(row)


    def create_native_review(self, workspace, base, head, diff_sha256):
        """Trusted native controller only; atomically persist exact approved refs."""
        if (not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", workspace)
                or not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (base, head))
                or base == head or not re.fullmatch(r"[0-9a-f]{64}", diff_sha256)):
            raise ValueError("Invalid native review identity")
        key = str(uuid4())
        evidence = {"workspace": workspace, "base_sha": base, "head_sha": head,
                    "diff_sha256": diff_sha256, "channel": "native-dialog"}
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO developer_records VALUES (?,?,?,?,?,?)",
                       (key, "review", "Native review " + workspace, json.dumps(evidence), "approved", self.now()))
            db.execute("INSERT INTO developer_review_refs VALUES (?,?,?,?)", (key, workspace, base, head))
            db.execute("INSERT INTO developer_events VALUES (?,?,?,?)",
                       (str(uuid4()), key, json.dumps({"action": "native-approve", **evidence}), self.now()))
        return {"id": key, "state": "approved", **evidence}


    def import_external_draft(self, record):
        """Idempotent local import; never overwrite a record or import authority."""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return self.import_external_in(db, record)

    @classmethod
    def import_external_in(cls, db, record, *, strict_snapshot=False):
        """Caller owns admission and transaction. Remote data remains a draft."""
        if not isinstance(record, dict) or set(record) != {"source", "kind", "title", "body", "sha256"}:
            raise ValueError("Invalid external draft")
        source, kind, title, body = (record[k] for k in ("source", "kind", "title", "body"))
        if (not isinstance(source, str) or not re.fullmatch(
                r"github:[a-z0-9][a-z0-9_.-]{0,99}/[a-z0-9][a-z0-9_.-]{0,99}:(issue|review|release):[1-9][0-9]{0,14}", source)
                or kind not in {"issue", "review", "release"} or source.split(":")[-2] != kind
                or not isinstance(title, str) or not title.strip() or len(title) > 200
                or not isinstance(body, str) or len(body) > 16000):
            raise ValueError("Invalid external draft identity")
        canonical = {k: record[k] for k in ("source", "kind", "title", "body")}
        digest = hashlib.sha256(json.dumps(canonical, ensure_ascii=True, sort_keys=True,
                                          separators=(",", ":")).encode()).hexdigest()
        if digest != record["sha256"]:
            raise ValueError("External draft digest mismatch")
        key = str(uuid5(NAMESPACE_URL, source))
        existing = db.execute("SELECT state FROM developer_records WHERE id=?", (key,)).fetchone()
        if existing:
            if strict_snapshot:
                events = db.execute("SELECT event FROM developer_events WHERE record_id=? ORDER BY rowid LIMIT 10001", (key,))
                matches = []
                for count, (raw,) in enumerate(events, 1):
                    if count > 10000:
                        raise ValueError("External record history exceeds capacity")
                    try:
                        event = json.loads(raw)
                    except (ValueError, TypeError):
                        continue
                    if isinstance(event, dict) and event.get("action") == "external-import":
                        matches.append((event.get("source"), event.get("sha256")))
                if matches != [(source, digest)]:
                    raise ValueError("External snapshot differs; local record preserved")
            return {"id": key, "state": existing[0], "imported": False}
        if strict_snapshot and (db.execute("SELECT COUNT(*) FROM developer_records").fetchone()[0] >= 1000
                                or db.execute("SELECT COUNT(*) FROM developer_events").fetchone()[0] >= 10000):
            raise ValueError("Developer record capacity reached")
        db.execute("INSERT INTO developer_records VALUES (?,?,?,?,?,?)",
                   (key, kind, title, body, "draft", cls.now()))
        db.execute("INSERT INTO developer_events VALUES (?,?,?,?)",
                   (str(uuid4()), key, json.dumps({"action": "external-import", "source": source,
                                                 "sha256": digest}), cls.now()))
        return {"id": key, "state": "draft", "imported": True}
