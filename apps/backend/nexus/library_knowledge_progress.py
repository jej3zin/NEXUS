"""Private durable metadata-only ledger for reviewed library occurrences.

No content, canonical memory writes, search index or publication authority.
Controller owns the dedicated file DB and trusted source configuration.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
import json
import os
import stat

from . import library_knowledge_classification as classification
from . import library_knowledge_reader as reader
from .library_knowledge_preview import _digest
from .library_acquisition_guardian import _check_db_directory
from .library_acquisition_handoff import _database_identity, _durable
from .library_catalog_guardian import _authorize, _cancelled
from .library_quarantine_worker import worker_lease
from .guardian import Decision

CREATE = "library.knowledge.job.create"
CHECKPOINT = "library.knowledge.job.checkpoint"
INSPECT = "library.knowledge.job.inspect"
MAX_JOBS = 16
BATCH_SIZE = 8
VERSION = 1

_DDL = {
    "knowledge_library_jobs": """CREATE TABLE knowledge_library_jobs (
        identity TEXT PRIMARY KEY CHECK(length(identity)=64),
        scope_sha256 TEXT NOT NULL CHECK(length(scope_sha256)=64),
        preview_identity TEXT NOT NULL CHECK(length(preview_identity)=64),
        source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
        batch_sha256 TEXT NOT NULL CHECK(length(batch_sha256)=64),
        classification_sha256 TEXT NOT NULL CHECK(length(classification_sha256)=64),
        total INTEGER NOT NULL CHECK(total BETWEEN 1 AND 100),
        completed INTEGER NOT NULL CHECK(completed BETWEEN 0 AND total)
    ) WITHOUT ROWID""",
    "knowledge_library_checkpoints": """CREATE TABLE knowledge_library_checkpoints (
        identity TEXT NOT NULL CHECK(length(identity)=64),
        ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 100),
        record_sha256 TEXT NOT NULL CHECK(length(record_sha256)=64),
        evidence_class TEXT NOT NULL CHECK(evidence_class IN
            ('fact_claim','hypothesis','opinion','fiction','unknown')),
        checkpoint_sha256 TEXT NOT NULL CHECK(length(checkpoint_sha256)=64),
        PRIMARY KEY(identity, ordinal)
    ) WITHOUT ROWID""",
}


def _hash(value):
    return sha256(json.dumps(value, separators=(",", ":"), ensure_ascii=True).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class Job:
    identity: str
    scope_sha256: str
    plan: classification.ClassificationPlan


@dataclass(frozen=True)
class Progress:
    identity: str
    completed: int
    total: int
    checkpoint_sha256: tuple[str, ...]
    content_review_required: bool = field(default=True, init=False)
    factual_verification: bool = field(default=False, init=False)
    production_qualified: bool = field(default=False, init=False)


def plan(scope, claim, candidate, decisions):
    if type(scope) is not reader.Scope:
        raise ValueError("Expected trusted knowledge scope")
    scope_digest = _hash(scope.approval_scope(claim))
    labels = classification.plan(candidate, decisions)
    if not compare_digest(labels.source_sha256, claim.sha256):
        raise ValueError("Source/preview digest mismatch")
    identity = _hash(["library-knowledge-ledger-v1", scope_digest, labels.identity, BATCH_SIZE])
    return Job(identity, scope_digest, labels)


def _expected(scope, claim, candidate, decisions, expected_job_sha256):
    job = plan(scope, claim, candidate, decisions)
    if not compare_digest(job.identity, _digest(expected_job_sha256)):
        raise ValueError("Exact knowledge job changed")
    return job


def _file_identity(db, directory_fd):
    _check_db_directory(db, directory_fd)
    identity = _database_identity(db)
    entries = db.execute("PRAGMA database_list").fetchall()
    if any(row[1] not in ("main", "temp") for row in entries):
        raise PermissionError("Attached database not permitted")
    path = next(row[2] for row in entries if row[1] == "main")
    info = os.stat(os.path.basename(path), dir_fd=directory_fd, follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
            or info.st_uid != os.getuid() or info.st_nlink != 1
            or (info.st_dev, info.st_ino) != identity):
        raise PermissionError("Private knowledge ledger file required")
    return identity


def _recheck(db, directory_fd, identity):
    if _file_identity(db, directory_fd) != identity:
        raise PermissionError("Knowledge ledger database identity changed")


@contextmanager
def _transaction(db, *, write=True):
    _durable(db)
    db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def _objects(db):
    return [tuple(row) for row in db.execute(
        "SELECT type,name,sql FROM main.sqlite_schema WHERE name NOT GLOB 'sqlite_*' ORDER BY name LIMIT 3")]


def _schema(db):
    if (db.execute("PRAGMA main.user_version").fetchone()[0] != VERSION
            or _objects(db) != [("table", name, ddl) for name, ddl in sorted(_DDL.items())]):
        raise ValueError("Unexpected dedicated knowledge ledger schema")


def initialize(db, directory_fd):
    """Trusted setup only; refuse attaching to an existing unrelated DB."""
    with worker_lease(directory_fd) as owned:
        _durable(db)
        identity = _file_identity(db, owned)
        with _transaction(db):
            if db.execute("PRAGMA main.user_version").fetchone()[0] == 0:
                if _objects(db):
                    raise ValueError("Expected empty dedicated knowledge ledger")
                for statement in _DDL.values():
                    db.execute(statement)
                db.execute("PRAGMA main.user_version=1")
            _schema(db)
            _recheck(db, owned, identity)


def _new_job(db, job):
    if db.execute("SELECT 1 FROM main.knowledge_library_jobs WHERE identity=?",
                  (job.identity,)).fetchone():
        raise ValueError("Knowledge job already exists")
    if db.execute("SELECT 1 FROM main.knowledge_library_checkpoints WHERE identity=? LIMIT 1",
                  (job.identity,)).fetchone():
        raise ValueError("Orphan knowledge checkpoints")
    if db.execute("SELECT count(*) FROM main.knowledge_library_jobs").fetchone()[0] >= MAX_JOBS:
        raise ValueError("Knowledge ledger capacity reached")


def _metadata(job):
    p = job.plan
    return (job.scope_sha256, p.preview_identity, p.source_sha256,
            p.batch_sha256, p.identity, len(p.decisions))


def _checkpoint_digest(job, previous, decision):
    return _hash(["library-knowledge-checkpoint-v1", job.identity, previous,
                  decision.ordinal, decision.record_sha256, decision.evidence_class.value])


def _load(db, job, check):
    _schema(db)
    row = db.execute("""SELECT scope_sha256,preview_identity,source_sha256,batch_sha256,
        classification_sha256,total,completed FROM main.knowledge_library_jobs
        WHERE identity=?""", (job.identity,)).fetchone()
    if row is None or tuple(row[:6]) != _metadata(job):
        raise ValueError("Unknown or invalid exact knowledge job")
    completed = row[6]
    total = len(job.plan.decisions)
    if (type(completed) is not int or not 0 <= completed <= total
            or (completed != total and completed % BATCH_SIZE)):
        raise ValueError("Invalid knowledge progress")
    rows = db.execute("""SELECT ordinal,record_sha256,evidence_class,checkpoint_sha256
        FROM main.knowledge_library_checkpoints WHERE identity=? ORDER BY ordinal LIMIT 101""",
        (job.identity,)).fetchall()
    if len(rows) != completed:
        raise ValueError("Invalid knowledge checkpoint coverage")
    digests = []
    previous = job.identity
    for row, decision in zip(rows, job.plan.decisions):
        check()
        digest = _checkpoint_digest(job, previous, decision)
        if tuple(row) != (decision.ordinal, decision.record_sha256,
                          decision.evidence_class.value, digest):
            raise ValueError("Knowledge checkpoint integrity mismatch")
        digests.append(digest)
        previous = digest
    return Progress(job.identity, completed, total, tuple(digests))


def _checks(guardian, actions, cancelled):
    epoch = _authorize(guardian, actions)

    def stop():
        return _cancelled(guardian, epoch, cancelled)

    def check():
        if stop():
            raise InterruptedError("Knowledge ledger operation interrupted or revoked")
    check()
    return epoch, stop, check


def _read(guardian, scope, claim, candidate, approval, stop):
    actual = reader.guarded_preview(guardian, scope, claim, approval=approval, cancelled=stop)
    if actual != candidate:
        raise PermissionError("Knowledge source preview changed")
    return actual


def guarded_create(guardian, db, directory_fd, scope, claim, candidate, decisions, *,
                   expected_job_sha256, source_approval, classification_approval, cancelled):
    """Consume fresh source and exact label approvals before creating a job."""
    actions = (CREATE, reader.READ, reader.PREVIEW, classification.CLASSIFY)
    epoch, stop, check = _checks(guardian, actions, cancelled)
    job = _expected(scope, claim, candidate, decisions, expected_job_sha256)
    with worker_lease(directory_fd) as owned:
        _durable(db)
        identity = _file_identity(db, owned)
        with _transaction(db, write=False):
            _schema(db)
            _new_job(db, job)
        actual = _read(guardian, scope, claim, candidate, source_approval, stop)
        receipt = classification.guarded_review(guardian, actual, decisions,
            expected_plan_sha256=job.plan.identity, approval=classification_approval, cancelled=stop)
        if receipt.plan != job.plan:
            raise PermissionError("Classification receipt changed")
        check()
        with guardian.authorized_publication(epoch, actions), _transaction(db):
            _recheck(db, owned, identity)
            _schema(db)
            if (guardian.policy.evaluate(reader.ELIGIBILITY) != Decision.APPROVAL_REQUIRED
                    or guardian.policy.evaluate(classification.REVIEW) != Decision.APPROVAL_REQUIRED):
                raise PermissionError("Knowledge approval policy changed")
            _new_job(db, job)
            db.execute("INSERT INTO main.knowledge_library_jobs VALUES (?,?,?,?,?,?,?,0)",
                       (job.identity, *_metadata(job)))
            check()
        return Progress(job.identity, 0, len(decisions), ())


def guarded_checkpoint(guardian, db, directory_fd, scope, claim, candidate, decisions, *,
                       expected_job_sha256, expected_revision, source_approval, cancelled):
    """Resume exact next bounded batch; source re-read with fresh approval.

    Historical label review is not authorization to act: CHECKPOINT action
    and fresh source approval are required each time. No automatic retry.
    """
    actions = (CHECKPOINT, reader.READ, reader.PREVIEW)
    epoch, stop, check = _checks(guardian, actions, cancelled)
    job = _expected(scope, claim, candidate, decisions, expected_job_sha256)
    if type(expected_revision) is not int or not 0 <= expected_revision < len(decisions):
        raise ValueError("Invalid knowledge checkpoint revision")
    with worker_lease(directory_fd) as owned:
        _durable(db)
        identity = _file_identity(db, owned)
        with _transaction(db, write=False):
            progress = _load(db, job, check)
            if progress.completed != expected_revision:
                raise ValueError("Stale knowledge checkpoint revision")
        _read(guardian, scope, claim, candidate, source_approval, stop)
        check()
        with guardian.authorized_publication(epoch, actions), _transaction(db):
            _recheck(db, owned, identity)
            if (guardian.policy.evaluate(reader.ELIGIBILITY) != Decision.APPROVAL_REQUIRED
                    or guardian.policy.evaluate(classification.REVIEW) != Decision.APPROVAL_REQUIRED):
                raise PermissionError("Knowledge approval policy changed")
            current = _load(db, job, check)
            if current != progress:
                raise ValueError("Knowledge progress changed")
            digests = list(progress.checkpoint_sha256)
            previous = digests[-1] if digests else job.identity
            for decision in job.plan.decisions[expected_revision:expected_revision+BATCH_SIZE]:
                check()
                digest = _checkpoint_digest(job, previous, decision)
                db.execute("INSERT INTO main.knowledge_library_checkpoints VALUES (?,?,?,?,?)",
                    (job.identity, decision.ordinal, decision.record_sha256, decision.evidence_class.value, digest))
                digests.append(digest)
                previous = digest
            changed = db.execute("""UPDATE main.knowledge_library_jobs SET completed=?
                WHERE identity=? AND completed=?""", (len(digests), job.identity, expected_revision))
            if changed.rowcount != 1:
                raise ValueError("Stale knowledge job")
            check()
            return Progress(job.identity, len(digests), progress.total, tuple(digests))


def guarded_inspect(guardian, db, directory_fd, scope, claim, candidate, decisions, *,
                    expected_job_sha256, cancelled):
    """Historical metadata inspection only. No current source clearance."""
    epoch, _, check = _checks(guardian, (INSPECT,), cancelled)
    job = _expected(scope, claim, candidate, decisions, expected_job_sha256)
    with worker_lease(directory_fd) as owned:
        _durable(db)
        identity = _file_identity(db, owned)
        with guardian.authorized_publication(epoch, (INSPECT,)), _transaction(db, write=False):
            _recheck(db, owned, identity)
            result = _load(db, job, check)
            check()
            return result
