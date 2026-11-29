"""Versioned declarative skills. Only fixed, local, read-only operations."""
from contextlib import closing
from nexus.memory import active_clause
from datetime import datetime, timezone
import hashlib
import json
import re
import sqlite3
from time import monotonic
from uuid import UUID

SLUG = re.compile(r"[a-z][a-z0-9-]{0,39}\Z")
CAPABILITIES = {"text.normalize": (), "text.lower": (), "text.upper": (), "text.words": (), "memory.count": ("memory.read",)}
TRANSFORMS = {"text.normalize", "text.lower", "text.upper"}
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
    if kind == "text.lower":
        return {"text": validate_input(text.lower())}
    if kind == "text.upper":
        return {"text": validate_input(text.upper())}
    if kind == "text.words":
        return {"words": len(text.split())}
    if kind == "memory.count":
        count = lookup(text)
        if type(count) is not int or not 0 <= count <= 5:
            raise ValueError("Invalid memory count")
        return {"matches_up_to_five": count}
    raise ValueError("Unknown operation")


def evaluate(kind):
    # Fixed deterministic fixtures, not self-reported assertions from a model.
    expected = {
        "text.normalize": ({"text": "hello world"}, {"text": "NEXUS"}),
        "text.lower": ({"text": "  hello   world "}, {"text": "nexus"}),
        "text.upper": ({"text": "  HELLO   WORLD "}, {"text": "NEXUS"}),
        "text.words": ({"words": 2}, {"words": 1}),
        "memory.count": ({"matches_up_to_five": 2}, {"matches_up_to_five": 0}),
    }[kind]
    fixtures = list(zip(("  hello   world ", "NEXUS"), expected))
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
            db.execute("""CREATE TABLE IF NOT EXISTS skill_recipes (
              slug TEXT NOT NULL, version INTEGER NOT NULL, dependencies TEXT NOT NULL,
              fixtures TEXT NOT NULL, PRIMARY KEY(slug,version))""")
            db.execute("""CREATE TABLE IF NOT EXISTS skill_active (
              slug TEXT PRIMARY KEY, version INTEGER NOT NULL)""")
            db.execute("CREATE TABLE IF NOT EXISTS skill_generation (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL)")
            db.execute("INSERT OR IGNORE INTO skill_generation VALUES (1,0)")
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
        recipe = db.execute("SELECT dependencies,fixtures FROM skill_recipes WHERE slug=? AND version=?", (slug,version)).fetchone()
        value["dependencies"] = json.loads(recipe["dependencies"]) if recipe else []
        value["fixtures"] = json.loads(recipe["fixtures"]) if recipe else []
        value["capabilities"] = list(CAPABILITIES[value["operation"]])
        value["active"] = db.execute("SELECT 1 FROM skill_active WHERE slug=? AND version=?", (slug, version)).fetchone() is not None
        value["dependencies_ready"] = all(db.execute("SELECT 1 FROM skill_active WHERE slug=? AND version=?", (ref["slug"],ref["version"])).fetchone() is not None for ref in value["dependencies"])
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

    def propose(self, guardian, learning, slug, description, kind, learning_id, dependencies=None, fixtures=None):
        if not isinstance(slug, str) or not SLUG.fullmatch(slug) or not isinstance(kind, str) or kind not in CAPABILITIES:
            raise ValueError("Invalid skill or operation")
        if not isinstance(description, str) or not description.strip() or len(description) > 500:
            raise ValueError("Invalid description")
        dependencies = [] if dependencies is None else dependencies
        fixtures = [] if fixtures is None else fixtures
        validate_recipe(dependencies, fixtures, kind)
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
                self.dependencies(db, slug, dependencies, active=False)
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT count(*) FROM skill_versions").fetchone()[0] >= LIMIT:
                    raise ValueError("Catalog capacity reached")
                version = db.execute("SELECT coalesce(max(version),0)+1 FROM skill_versions WHERE slug=?", (slug,)).fetchone()[0]
                db.execute("INSERT INTO skill_versions VALUES (?,?,?,?,?,?,'draft',NULL,NULL,?)",
                           (slug, version, description, kind, learning_id, digest, now()))
                db.execute("INSERT INTO skill_recipes VALUES (?,?,?,?)", (slug,version,json.dumps(dependencies),json.dumps(fixtures)))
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
            kinds = self.dependencies(db, slug, value["dependencies"], active=False)
            if value["fixtures"]:
                report = dict(report, suite="fixed-v1+custom-v1")
                for fixture in value["fixtures"]:
                    report["total"] += 1
                    report["passed"] += int(matches_fixture(kinds, value["operation"], fixture))
            passed = report["passed"] == report["total"]
            db.execute("UPDATE skill_versions SET state=?,evaluation=? WHERE slug=? AND version=?",
                       ("validated" if passed else "draft", json.dumps(report), slug, version))
            self.event(db, slug, version, "validated" if passed else "evaluation_failed")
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
            self.dependencies(db, slug, value["dependencies"], active=True)
            db.execute("INSERT INTO skill_active VALUES (?,?) ON CONFLICT(slug) DO UPDATE SET version=excluded.version", (slug,version))
            db.execute("UPDATE skill_generation SET revision=revision+1 WHERE id=1")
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
            db.execute("UPDATE skill_generation SET revision=revision+1 WHERE id=1")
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
            kinds = self.dependencies(db, slug, value["dependencies"], active=True)
            epoch = guardian.epoch
            revision = self.activation_revision(db)
        deadline = monotonic() + 1.0

        def lookup(query):
            # Bounded local read; no content is returned, no arbitrary SQL.
            with closing(self.connect()) as db:
                db.execute("PRAGMA query_only=ON")
                db.set_progress_handler(lambda: int(monotonic() >= deadline or guardian.epoch != epoch), 1000)
                try:
                    return db.execute("SELECT count(*) FROM (SELECT 1 FROM memories WHERE instr(lower(content),lower(?))>0 AND "+active_clause(db)+" LIMIT 5)", (query,)).fetchone()[0]
                except sqlite3.OperationalError as error:
                    raise ValueError("Local search interrupted or unavailable") from error

        result = pipeline(kinds, value["operation"], text, lookup, lambda: guardian.epoch == epoch and monotonic() < deadline)
        with guardian.lock, closing(self.connect()) as db, db:
            guardian.require("skills.run")
            for cap in value["capabilities"]:
                guardian.require(cap)
            self.dependencies(db, slug, value["dependencies"], active=True)
            if guardian.epoch != epoch or monotonic() >= deadline or revision != self.activation_revision(db) or not self.row(db, slug, version)["active"]:
                raise PermissionError("Skill revoked or timed out")
            self.event(db, slug, version, "executed")
        return {"slug": slug, "version": version, "output": result}

    @staticmethod
    def activation_revision(db):
        return db.execute("SELECT revision FROM skill_generation WHERE id=1").fetchone()[0]

    def dependencies(self, db, slug, references, *, active):
        # Only leaf text transforms from distinct skills: no recursion or dependency cycles.
        kinds = []
        for ref in references:
            if ref["slug"] == slug:
                raise ValueError("Self dependency forbidden")
            value = self.row(db, ref["slug"], ref["version"])
            if value["state"] != "approved" or value["operation"] not in TRANSFORMS or value["dependencies"]:
                raise ValueError("Dependency must be an approved leaf text transform")
            if active and not value["active"]:
                raise PermissionError("Pinned dependency not active")
            kinds.append(value["operation"])
        return kinds

    def discover(self, guardian):
        with guardian.lock, closing(self.connect()) as db:
            guardian.require("skills.read")
            result = []
            for row in db.execute("SELECT slug,version FROM skill_active ORDER BY slug LIMIT 100").fetchall():
                value = self.row(db, *row)
                try:
                    guardian.require("skills.run")
                    for cap in value["capabilities"]:
                        guardian.require(cap)
                    self.dependencies(db, value["slug"], value["dependencies"], active=True)
                except (PermissionError, ValueError, KeyError):
                    continue
                if value["state"] == "approved":
                    result.append({k: value[k] for k in ("slug","version","operation","capabilities")})
            return result[:20]

    def compare(self, guardian, slug, version, baseline):
        with guardian.lock, closing(self.connect()) as db:
            guardian.require("skills.evaluate")
            candidate = self.row(db, slug, version)
            previous = self.row(db, slug, baseline)
            if not candidate["fixtures"] or baseline == version:
                raise ValueError("Distinct versions and candidate fixtures required")
            reports = []
            for value in (candidate, previous):
                for cap in value["capabilities"]:
                    guardian.require(cap)
                kinds = self.dependencies(db, slug, value["dependencies"], active=False)
                reports.append({"version": value["version"], "passed": sum(
                    matches_fixture(kinds, value["operation"], fixture) for fixture in candidate["fixtures"]),
                    "total": len(candidate["fixtures"])})
            return {"candidate": reports[0], "baseline": reports[1], "simulated_memory": True,
                    "suite": "candidate-custom-v1"}


def validate_recipe(dependencies, fixtures, kind):
    if not isinstance(dependencies, list) or len(dependencies) > 3 or not isinstance(fixtures, list) or len(fixtures) > 8:
        raise ValueError("Recipe limits exceeded")
    seen = set()
    for ref in dependencies:
        if not isinstance(ref, dict) or set(ref) != {"slug","version"} or not isinstance(ref["slug"],str) or not SLUG.fullmatch(ref["slug"]) or type(ref["version"]) is not int or not 1 <= ref["version"] <= LIMIT or ref["slug"] in seen:
            raise ValueError("Invalid pinned dependency")
        seen.add(ref["slug"])
    if dependencies and not fixtures:
        raise ValueError("Composition requires explicit fixtures")
    key = "text" if kind in TRANSFORMS else "words" if kind == "text.words" else "matches_up_to_five"
    for fixture in fixtures:
        if not isinstance(fixture,dict) or set(fixture) != {"text","expected"}:
            raise ValueError("Invalid fixture")
        validate_input(fixture["text"])
        expected = fixture["expected"]
        if not isinstance(expected,dict) or set(expected) != {key}:
            raise ValueError("Invalid output contract")
        value = expected[key]
        if key == "text":
            validate_input(value)
        elif type(value) is not int or not 0 <= value <= (5 if key == "matches_up_to_five" else 200):
            raise ValueError("Invalid expected count")


def pipeline(kinds, kind, text, lookup, check=lambda: True):
    for transform in kinds:
        if not check():
            raise PermissionError("Skill revoked or timed out")
        text = operation(transform, text, lookup)["text"]
    if not check():
        raise PermissionError("Skill revoked or timed out")
    return operation(kind, text, lookup)


def matches_fixture(kinds, kind, fixture):
    # Same deterministic memory fixture for both versions, no real memory access.
    try:
        return pipeline(kinds, kind, fixture["text"], lambda q: 0 if q == "NEXUS" else 2) == fixture["expected"]
    except ValueError:
        return False
