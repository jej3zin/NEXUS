"""Versioned declarative skills. Only fixed, local, read-only operations."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import re
import sqlite3
from time import monotonic
from uuid import UUID

SLUG = re.compile(r"[a-z][a-z0-9-]{0,39}\Z")
CAPABILITIES = {"text.normalize": (), "memory.count": ("memory.read",)}
LIMIT = 100


def now():
    return datetime.now(timezone.utc).isoformat()


def validate_input(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 200:
        raise ValueError("Expected non-empty text of at most 200 characters")
    return text


def operation(kind, text, lookup):
    text = validate_input(text)
    if kind == "text.normalize":
        return {"text": " ".join(text.split())}
    if kind == "memory.count":
        count = lookup(text)
        if type(count) is not int or not 0 <= count <= 5:
            raise ValueError("Invalid memory count")
        return {"matches_up_to_five": count}
    raise ValueError("Unknown operation")


def evaluate(kind):
    # Fixed deterministic fixtures, not self-reported assertions from a model.
    fixtures = [
        ("  hello   world ", {"text": "hello world"} if kind == "text.normalize" else {"matches_up_to_five": 2}),
        ("NEXUS", {"text": "NEXUS"} if kind == "text.normalize" else {"matches_up_to_five": 0}),
    ]
    checks = []
    for text, expected in fixtures:
        checks.append(operation(kind, text, lambda q: 0 if q == "NEXUS" else 2) == expected)
    for text in ("", "   ", "x"*201, None):
        try:
            operation(kind, text, lambda _: 0)
        except ValueError:
            checks.append(True)
        else:
            checks.append(False)
    return {"passed": sum(checks), "total": len(checks), "suite": "fixed-v1", "simulated_memory": True}


class SkillStore:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS skill_versions (
              slug TEXT NOT NULL, version INTEGER NOT NULL, description TEXT NOT NULL,
              operation TEXT NOT NULL, learning_id TEXT NOT NULL, source_digest TEXT NOT NULL,
              state TEXT NOT NULL, evaluation TEXT, review_note TEXT, created_at TEXT NOT NULL,
              PRIMARY KEY(slug, version))""")
            db.execute("""CREATE TABLE IF NOT EXISTS skill_active (
              slug TEXT PRIMARY KEY, version INTEGER NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS skill_events (
              id INTEGER PRIMARY KEY, slug TEXT NOT NULL, version INTEGER NOT NULL,
              action TEXT NOT NULL, timestamp TEXT NOT NULL)""")

    def connect(self):
        db = sqlite3.connect(self.path.absolute().as_uri()+"?mode=rw", uri=True, timeout=0.5)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def event(db, slug, version, action):
        db.execute("INSERT INTO skill_events(slug,version,action,timestamp) VALUES (?,?,?,?)",
                   (slug, version, action, now()))
        db.execute("DELETE FROM skill_events WHERE id <= (SELECT max(id)-1000 FROM skill_events)")

    @staticmethod
    def row(db, slug, version):
        if not isinstance(slug, str) or not SLUG.fullmatch(slug) or type(version) is not int or not 1 <= version <= LIMIT:
            raise ValueError("Invalid skill identifier or version")
        row = db.execute("SELECT * FROM skill_versions WHERE slug=? AND version=?", (slug, version)).fetchone()
        if row is None:
            raise KeyError("Unknown skill version")
        value = dict(row)
        value["evaluation"] = json.loads(value["evaluation"]) if value["evaluation"] else None
        value["capabilities"] = list(CAPABILITIES[value["operation"]])
        value["active"] = db.execute("SELECT 1 FROM skill_active WHERE slug=? AND version=?", (slug, version)).fetchone() is not None
        return value

    def list(self, guardian):
        guardian.require("skills.read")
        with closing(self.connect()) as db:
            return [self.row(db, *r) for r in db.execute(
                "SELECT slug,version FROM skill_versions ORDER BY slug,version DESC LIMIT ?", (LIMIT,))]

    def audit(self, guardian):
        guardian.require("skills.read")
        with closing(self.connect()) as db:
            return [dict(r) for r in db.execute("SELECT * FROM skill_events ORDER BY id DESC LIMIT 100")]

    def propose(self, guardian, learning, slug, description, kind, learning_id):
        if not isinstance(slug, str) or not SLUG.fullmatch(slug) or kind not in CAPABILITIES:
            raise ValueError("Invalid skill or operation")
        if not isinstance(description, str) or not description.strip() or len(description) > 500:
            raise ValueError("Invalid description")
        learning_id = str(UUID(learning_id))
        with guardian.lock:
            guardian.require("skills.propose")
            guardian.require("learning.read")
            for cap in CAPABILITIES[kind]:
                guardian.require(cap)
            source = learning.get(learning_id)
            if not source or source["state"] != "approved":
                raise ValueError("Approved learning required")
            digest = hashlib.sha256(source["content"].encode()).hexdigest()
            with closing(self.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT count(*) FROM skill_versions").fetchone()[0] >= LIMIT:
                    raise ValueError("Catalog capacity reached")
                version = db.execute("SELECT coalesce(max(version),0)+1 FROM skill_versions WHERE slug=?", (slug,)).fetchone()[0]
                db.execute("INSERT INTO skill_versions VALUES (?,?,?,?,?,?,'draft',NULL,NULL,?)",
                           (slug, version, description, kind, learning_id, digest, now()))
                self.event(db, slug, version, "proposed")
                return self.row(db, slug, version)

    def validate(self, guardian, slug, version):
        with guardian.lock, closing(self.connect()) as db, db:
            guardian.require("skills.evaluate")
            value = self.row(db, slug, version)
            if value["state"] != "draft":
                raise ValueError("Only draft skills may be evaluated")
            for cap in value["capabilities"]:
                guardian.require(cap)
            db.execute("BEGIN IMMEDIATE")
            report = evaluate(value["operation"])
            if report["passed"] != report["total"]:
                raise ValueError("Evaluation failed")
            db.execute("UPDATE skill_versions SET state='validated',evaluation=? WHERE slug=? AND version=?",
                       (json.dumps(report), slug, version))
            self.event(db, slug, version, "validated")
            return self.row(db, slug, version)

    def review(self, guardian, slug, version, decision, note, confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit confirmation required")
        if decision not in {"approved", "rejected"} or not isinstance(note, str) or not note.strip() or len(note)>1000:
            raise ValueError("Invalid review")
        with guardian.lock, closing(self.connect()) as db, db:
            guardian.require("skills.review")
            value = self.row(db, slug, version)
            if value["state"] != "validated":
                raise ValueError("Validated skill required")
            if decision == "approved":
                for cap in value["capabilities"]:
                    guardian.require(cap)
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE skill_versions SET state=?,review_note=? WHERE slug=? AND version=?", (decision,note,slug,version))
            self.event(db, slug, version, decision)
            return self.row(db, slug, version)

    def activate(self, guardian, slug, version, confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit confirmation required")
        with guardian.lock, closing(self.connect()) as db, db:
            guardian.require("skills.activate")
            value = self.row(db, slug, version)
            if value["state"] != "approved":
                raise ValueError("Approved skill required")
            for cap in value["capabilities"]:
                guardian.require(cap)
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO skill_active VALUES (?,?) ON CONFLICT(slug) DO UPDATE SET version=excluded.version", (slug,version))
            self.event(db, slug, version, "activated")
            return self.row(db, slug, version)

    def deactivate(self, guardian, slug, version, confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit confirmation required")
        with guardian.lock, closing(self.connect()) as db, db:
            guardian.require("skills.activate")
            self.row(db, slug, version)
            if db.execute("DELETE FROM skill_active WHERE slug=? AND version=?", (slug,version)).rowcount != 1:
                raise ValueError("Skill version not active")
            self.event(db, slug, version, "deactivated")
            return self.row(db, slug, version)

    def run(self, guardian, slug, version, text):
        validate_input(text)
        with guardian.lock, closing(self.connect()) as db:
            guardian.require("skills.run")
            value = self.row(db, slug, version)
            if value["state"] != "approved" or not value["active"]:
                raise PermissionError("Active approved version required")
            for cap in value["capabilities"]:
                guardian.require(cap)
            epoch = guardian.epoch
        deadline = monotonic() + 1.0

        def lookup(query):
            # Bounded local read; no content is returned, no arbitrary SQL.
            with closing(self.connect()) as db:
                db.execute("PRAGMA query_only=ON")
                db.set_progress_handler(lambda: int(monotonic() >= deadline or guardian.epoch != epoch), 1000)
                try:
                    return db.execute("SELECT count(*) FROM (SELECT 1 FROM memories WHERE instr(lower(content),lower(?))>0 LIMIT 5)", (query,)).fetchone()[0]
                except sqlite3.OperationalError as error:
                    raise ValueError("Local search interrupted or unavailable") from error

        result = operation(value["operation"], text, lookup)
        with guardian.lock, closing(self.connect()) as db, db:
            guardian.require("skills.run")
            for cap in value["capabilities"]:
                guardian.require(cap)
            if guardian.epoch != epoch or monotonic() >= deadline or not self.row(db, slug, version)["active"]:
                raise PermissionError("Skill revoked or timed out")
            self.event(db, slug, version, "executed")
        return {"slug": slug, "version": version, "output": result}
