"""Internal bounded acquisition metadata store. No network or authorization."""
from dataclasses import dataclass
from enum import Enum
import re

from .library_acquisition_state import Event, State, transition

MAX_JOBS = 1024
MAX_REVISION = 256
MAX_PAGE = 128
_MAX_INT = 2**63 - 1
_APPLICATION_ID = 0x4E584151  # NXAQ
_ID = re.compile(r"[0-9a-f]{32}", re.ASCII)
_DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)


class Protocol(str, Enum):
    HTTP = "http"
    HTTPS = "https"
    BITTORRENT = "bittorrent"


@dataclass(frozen=True)
class Job:
    sequence: int
    request_id: str
    protocol: Protocol
    source_digest: str
    policy_digest: str
    max_bytes: int
    state: State
    revision: int


_SCHEMA_V1 = {
    "acquisition_jobs": """CREATE TABLE acquisition_jobs(
        sequence INTEGER PRIMARY KEY CHECK(sequence>0),
        request_id TEXT NOT NULL UNIQUE CHECK(length(request_id)=32),
        protocol TEXT NOT NULL CHECK(protocol IN ('http','https','bittorrent')),
        source_digest TEXT NOT NULL CHECK(length(source_digest)=64),
        policy_digest TEXT NOT NULL CHECK(length(policy_digest)=64),
        max_bytes INTEGER NOT NULL CHECK(max_bytes>0),
        state TEXT NOT NULL CHECK(state IN ('queued','transferring','verifying','paused',
            'interrupted','failed','cancelled','quarantined')),
        revision INTEGER NOT NULL CHECK(revision BETWEEN 0 AND 256)
    )""",
    "acquisition_history": """CREATE TABLE acquisition_history(
        request_id TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 256),
        previous_state TEXT NOT NULL,
        event TEXT NOT NULL,
        next_state TEXT NOT NULL,
        PRIMARY KEY(request_id,revision)
    ) WITHOUT ROWID""",
}

_SCHEMA_V2 = {**_SCHEMA_V1, "acquisition_partials": """CREATE TABLE acquisition_partials(
        request_id TEXT PRIMARY KEY,
        volume_uuid TEXT NOT NULL,
        storage_key TEXT NOT NULL CHECK(length(storage_key)=64),
        device INTEGER NOT NULL CHECK(device>=0),
        directory_inode INTEGER NOT NULL CHECK(directory_inode>0),
        file_inode INTEGER NOT NULL CHECK(file_inode>0),
        size INTEGER NOT NULL CHECK(size>=0),
        sha256 TEXT NOT NULL CHECK(length(sha256)=64),
        mtime_ns INTEGER NOT NULL,
        ctime_ns INTEGER NOT NULL
    ) WITHOUT ROWID"""}


_SCHEMA = {**_SCHEMA_V2, "acquisition_handoffs": """CREATE TABLE acquisition_handoffs(
        request_id TEXT PRIMARY KEY,
        binding TEXT NOT NULL CHECK(length(binding)=64),
        target TEXT NOT NULL CHECK(length(target)=64),
        item_id TEXT UNIQUE CHECK(item_id IS NULL OR length(item_id)=32)
    ) WITHOUT ROWID"""}

def _objects(db):
    return dict(db.execute("""SELECT name,sql FROM main.sqlite_schema
        WHERE name NOT GLOB 'sqlite_*'"""))


def _check_schema(db):
    if (db.execute("PRAGMA main.application_id").fetchone()[0] != _APPLICATION_ID
            or db.execute("PRAGMA main.user_version").fetchone()[0] != 3
            or _objects(db) != _SCHEMA):
        raise RuntimeError("Unsupported acquisition database schema")


def initialize(db):
    """Provision a dedicated database or migrate the exact R2/R3 schemas."""
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    db.execute("BEGIN IMMEDIATE")
    try:
        app = db.execute("PRAGMA main.application_id").fetchone()[0]
        version = db.execute("PRAGMA main.user_version").fetchone()[0]
        if app == version == 0 and not _objects(db):
            for sql in _SCHEMA.values():
                db.execute(sql)
            db.execute(f"PRAGMA main.application_id={_APPLICATION_ID}")
            db.execute("PRAGMA main.user_version=3")
        elif app == _APPLICATION_ID and version == 1 and _objects(db) == _SCHEMA_V1:
            db.execute(_SCHEMA["acquisition_partials"])
            db.execute(_SCHEMA["acquisition_handoffs"])
            db.execute("PRAGMA main.user_version=3")
        elif app == _APPLICATION_ID and version == 2 and _objects(db) == _SCHEMA_V2:
            db.execute(_SCHEMA["acquisition_handoffs"])
            db.execute("PRAGMA main.user_version=3")
        _check_schema(db)
        db.commit()
    except BaseException:
        db.rollback()
        raise


def _require_transaction(db):
    if not db.in_transaction:
        raise RuntimeError("Expected caller transaction")
    _check_schema(db)


def _validate_id(request_id):
    if type(request_id) is not str or not _ID.fullmatch(request_id):
        raise ValueError("Invalid acquisition request ID")


def _validate_request(request_id, protocol, source_digest, policy_digest, max_bytes):
    _validate_id(request_id)
    if not isinstance(protocol, Protocol):
        raise ValueError("Invalid acquisition protocol")
    for digest in (source_digest, policy_digest):
        if type(digest) is not str or not _DIGEST.fullmatch(digest):
            raise ValueError("Expected opaque SHA-256 reference")
    if type(max_bytes) is not int or not 1 <= max_bytes <= _MAX_INT:
        raise ValueError("Invalid acquisition byte budget")


def _job(row):
    if row is None:
        raise RuntimeError("Unknown acquisition request")
    sequence, request_id, protocol, source, policy, budget, state, revision = row
    protocol = Protocol(protocol)
    _validate_request(request_id, protocol, source, policy, budget)
    if type(sequence) is not int or sequence < 1 or type(revision) is not int or not 0 <= revision <= MAX_REVISION:
        raise RuntimeError("Invalid acquisition record")
    return Job(sequence, request_id, protocol, source, policy, budget, State(state), revision)


def _get(db, request_id):
    _validate_id(request_id)
    return _job(db.execute("""SELECT sequence,request_id,protocol,source_digest,
        policy_digest,max_bytes,state,revision FROM main.acquisition_jobs
        WHERE request_id=?""", (request_id,)).fetchone())


def enqueue(db, request_id, protocol, source_digest, policy_digest, max_bytes):
    """Idempotency is per request ID, not proof that source bytes are duplicates."""
    _require_transaction(db)
    _validate_request(request_id, protocol, source_digest, policy_digest, max_bytes)
    row = db.execute("SELECT 1 FROM main.acquisition_jobs WHERE request_id=?",
                     (request_id,)).fetchone()
    if row:
        job = _get(db, request_id)
        if (job.protocol, job.source_digest, job.policy_digest, job.max_bytes) != (
                protocol, source_digest, policy_digest, max_bytes):
            raise RuntimeError("Acquisition request ID conflict")
        return job
    if db.execute("SELECT count(*) FROM main.acquisition_jobs").fetchone()[0] >= MAX_JOBS:
        raise RuntimeError("Acquisition queue capacity reached")
    db.execute("""INSERT INTO main.acquisition_jobs
        (request_id,protocol,source_digest,policy_digest,max_bytes,state,revision)
        VALUES(?,?,?,?,?,'queued',0)""",
        (request_id, protocol.value, source_digest, policy_digest, max_bytes))
    return _get(db, request_id)


def page(db, *, after=0, limit=MAX_PAGE, state=None):
    _require_transaction(db)
    if type(after) is not int or not 0 <= after <= _MAX_INT:
        raise ValueError("Invalid acquisition cursor")
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValueError("Invalid acquisition page limit")
    if state is not None and not isinstance(state, State):
        raise ValueError("Invalid acquisition state filter")
    # Stable original FIFO ordering. Requeue preserves position.
    rows = db.execute("""SELECT sequence,request_id,protocol,source_digest,
        policy_digest,max_bytes,state,revision FROM main.acquisition_jobs
        WHERE sequence>? AND (? IS NULL OR state=?) ORDER BY sequence LIMIT ?""",
        (after, state.value if state is not None else None,
         state.value if state is not None else None, limit))
    return tuple(_job(row) for row in rows)


def apply_event(db, request_id, revision, event):
    """Generic metadata events cannot confirm quarantine."""
    if event is Event.QUARANTINE_CONFIRMED:
        raise PermissionError("Verified quarantine receipt required")
    return _apply_event(db, request_id, revision, event)


def _apply_event(db, request_id, revision, event):
    _require_transaction(db)
    if type(revision) is not int or not 0 <= revision < MAX_REVISION:
        raise ValueError("Invalid or exhausted acquisition revision")
    if event is Event.QUARANTINE_CONFIRMED:
        receipt = db.execute("SELECT item_id FROM main.acquisition_handoffs WHERE request_id=?", (request_id,)).fetchone()
        if not receipt or receipt[0] is None or not _ID.fullmatch(receipt[0]):
            raise PermissionError("Verified quarantine receipt required")
    job = _get(db, request_id)
    if job.revision != revision:
        raise RuntimeError("Stale acquisition revision")
    following = transition(job.state, event)
    # Reserve one final revision for interruption/failure/cancellation. A job
    # must never become active without capacity to record a safe stop.
    if revision + 1 == MAX_REVISION and following not in (
            State.INTERRUPTED, State.FAILED, State.CANCELLED):
        raise RuntimeError("Acquisition revision budget exhausted")
    db.execute("SAVEPOINT acquisition_event")
    try:
        updated = db.execute("""UPDATE main.acquisition_jobs SET state=?,revision=?
            WHERE request_id=? AND revision=? AND state=?""",
            (following.value, revision+1, request_id, revision, job.state.value))
        if updated.rowcount != 1:
            raise RuntimeError("Stale acquisition revision")
        db.execute("""INSERT INTO main.acquisition_history VALUES(?,?,?,?,?)""",
                   (request_id, revision+1, job.state.value, event.value, following.value))
        result = _get(db, request_id)
        db.execute("RELEASE acquisition_event")
        return result
    except BaseException:
        db.execute("ROLLBACK TO acquisition_event")
        db.execute("RELEASE acquisition_event")
        raise
