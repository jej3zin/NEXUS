"""Dedicated bounded seeding plan store; never a grant to share or open files."""
from dataclasses import asdict, dataclass
import hashlib
import json
import re

from .library_seeding_state import Event, State, transition

MAX_JOBS = 1024
MAX_PAGE = 128
MAX_REVISION = 256
# Qualification ceilings, not production defaults or throughput guarantees.
MAX_CONTENT_BYTES = 512 * 1024
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_RATE = 1024 * 1024
MAX_RUNTIME = 120
MAX_PEERS = 1
MAX_PLAN_AGE = 86400
_MAX_INT = 2**63 - 1
_APPLICATION_ID = 0x4E585345  # NXSE
_ID = re.compile(r"[0-9a-f]{32}", re.ASCII)
_DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)


@dataclass(frozen=True)
class Intent:
    request_id: str
    content_sha256: str
    metainfo_sha256: str
    rights_digest: str
    policy_digest: str
    audience_digest: str
    content_bytes: int
    max_upload_bytes: int
    max_rate_bytes_per_sec: int
    max_runtime_seconds: int
    max_peers: int
    expires_at: int

    def __post_init__(self):
        _validate_id(self.request_id)
        for value in (self.content_sha256, self.metainfo_sha256, self.rights_digest,
                      self.policy_digest, self.audience_digest):
            if type(value) is not str or not _DIGEST.fullmatch(value):
                raise ValueError("Expected opaque SHA-256 reference")
        for value, maximum in (
            (self.content_bytes, MAX_CONTENT_BYTES),
            (self.max_upload_bytes, MAX_UPLOAD_BYTES),
            (self.max_rate_bytes_per_sec, MAX_RATE),
            (self.max_runtime_seconds, MAX_RUNTIME),
            (self.max_peers, MAX_PEERS),
            (self.expires_at, _MAX_INT),
        ):
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError("Invalid seeding plan bound")

    def scope(self):
        """Hash all immutable fields; no source path, token or URL in scope."""
        value = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return "library.seeding.intent.v1:" + hashlib.sha256(value.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class Plan:
    sequence: int
    intent: Intent
    state: State
    revision: int


_COLUMNS = """sequence,request_id,content_sha256,metainfo_sha256,rights_digest,
    policy_digest,audience_digest,content_bytes,max_upload_bytes,
    max_rate_bytes_per_sec,max_runtime_seconds,max_peers,expires_at,state,revision"""
_V1_SCHEMA = {
    "seeding_plans": """CREATE TABLE seeding_plans(
        sequence INTEGER PRIMARY KEY CHECK(sequence>0),
        request_id TEXT NOT NULL UNIQUE CHECK(length(request_id)=32),
        content_sha256 TEXT NOT NULL CHECK(length(content_sha256)=64),
        metainfo_sha256 TEXT NOT NULL CHECK(length(metainfo_sha256)=64),
        rights_digest TEXT NOT NULL CHECK(length(rights_digest)=64),
        policy_digest TEXT NOT NULL CHECK(length(policy_digest)=64),
        audience_digest TEXT NOT NULL CHECK(length(audience_digest)=64),
        content_bytes INTEGER NOT NULL CHECK(content_bytes BETWEEN 1 AND 524288),
        max_upload_bytes INTEGER NOT NULL CHECK(max_upload_bytes BETWEEN 1 AND 2097152),
        max_rate_bytes_per_sec INTEGER NOT NULL CHECK(max_rate_bytes_per_sec BETWEEN 1 AND 1048576),
        max_runtime_seconds INTEGER NOT NULL CHECK(max_runtime_seconds BETWEEN 1 AND 120),
        max_peers INTEGER NOT NULL CHECK(max_peers=1),
        expires_at INTEGER NOT NULL CHECK(expires_at>0),
        state TEXT NOT NULL CHECK(state IN ('proposed','verifying','verified','seeding',
            'paused','interrupted','blocked','finished','cancelled')),
        revision INTEGER NOT NULL CHECK(revision BETWEEN 0 AND 256)
    )""",
    "seeding_history": """CREATE TABLE seeding_history(
        request_id TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 256),
        previous_state TEXT NOT NULL,
        event TEXT NOT NULL,
        next_state TEXT NOT NULL,
        PRIMARY KEY(request_id,revision)
    ) WITHOUT ROWID""",
}

_SCHEMA = {**_V1_SCHEMA, "seeding_fixture_attempts": """CREATE TABLE seeding_fixture_attempts(
        request_id TEXT NOT NULL,
        attempt_id TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK(revision BETWEEN 0 AND 256),
        reserved INTEGER NOT NULL CHECK(reserved BETWEEN 1 AND 2097152),
        confirmed INTEGER NOT NULL CHECK(confirmed BETWEEN 0 AND reserved),
        status TEXT NOT NULL CHECK(status IN ('active','completed','recovered','legacy')),
        PRIMARY KEY(request_id,attempt_id)
    ) WITHOUT ROWID"""}


def _objects(db):
    return dict(db.execute("""SELECT name,sql FROM main.sqlite_schema
        WHERE name NOT GLOB 'sqlite_*'"""))


def _check_schema(db):
    if (db.execute("PRAGMA main.application_id").fetchone()[0] != _APPLICATION_ID
            or db.execute("PRAGMA main.user_version").fetchone()[0] != 2
            or _objects(db) != _SCHEMA):
        raise RuntimeError("Unsupported seeding database schema")


def initialize(db):
    """Trusted provisioner: new or exact existing dedicated database only."""
    if db.in_transaction:
        raise RuntimeError("Expected idle seeding connection")
    db.execute("BEGIN IMMEDIATE")
    try:
        app = db.execute("PRAGMA main.application_id").fetchone()[0]
        version = db.execute("PRAGMA main.user_version").fetchone()[0]
        if app == version == 0 and not _objects(db):
            for sql in _SCHEMA.values():
                db.execute(sql)
            db.execute(f"PRAGMA main.application_id={_APPLICATION_ID}")
            db.execute("PRAGMA main.user_version=2")
        elif app == _APPLICATION_ID and version == 1 and _objects(db) == _V1_SCHEMA:
            # V1 had no upload accounting. Preserve every old plan but charge
            # its entire budget as unknown; never manufacture unused quota.
            db.execute(_SCHEMA["seeding_fixture_attempts"])
            db.execute("""INSERT INTO main.seeding_fixture_attempts
                SELECT request_id,'legacy',revision,max_upload_bytes,0,'legacy'
                FROM main.seeding_plans""")
            db.execute("PRAGMA main.user_version=2")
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
        raise ValueError("Invalid seeding request ID")


def _plan(row):
    if row is None:
        raise RuntimeError("Unknown seeding plan")
    sequence, *values, state, revision = row
    if (type(sequence) is not int or sequence < 1
            or type(revision) is not int or not 0 <= revision <= MAX_REVISION):
        raise RuntimeError("Invalid seeding plan")
    return Plan(sequence, Intent(*values), State(state), revision)


def _get(db, request_id):
    _validate_id(request_id)
    return _plan(db.execute(f"SELECT {_COLUMNS} FROM main.seeding_plans WHERE request_id=?",
                            (request_id,)).fetchone())


def enqueue(db, intent):
    """Save proposed metadata, not rights proof, security evidence or a grant."""
    _require_transaction(db)
    if type(intent) is not Intent:
        raise ValueError("Expected seeding intent")
    # Even a trusted caller must supply a valid immutable intent.
    intent.__post_init__()
    if db.execute("SELECT 1 FROM main.seeding_plans WHERE request_id=?",
                  (intent.request_id,)).fetchone():
        plan = _get(db, intent.request_id)
        if plan.intent != intent:
            raise RuntimeError("Seeding request ID conflict")
        return plan
    if db.execute("SELECT count(*) FROM main.seeding_plans").fetchone()[0] >= MAX_JOBS:
        raise RuntimeError("Seeding queue capacity reached")
    db.execute("""INSERT INTO main.seeding_plans(
        request_id,content_sha256,metainfo_sha256,rights_digest,policy_digest,
        audience_digest,content_bytes,max_upload_bytes,max_rate_bytes_per_sec,
        max_runtime_seconds,max_peers,expires_at,state,revision)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'proposed',0)""", tuple(asdict(intent).values()))
    return _get(db, intent.request_id)


def page(db, *, after=0, limit=MAX_PAGE, state=None):
    _require_transaction(db)
    if type(after) is not int or not 0 <= after <= _MAX_INT:
        raise ValueError("Invalid seeding cursor")
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValueError("Invalid seeding page limit")
    if state is not None and not isinstance(state, State):
        raise ValueError("Invalid seeding state filter")
    value = None if state is None else state.value
    return tuple(_plan(row) for row in db.execute(f"""SELECT {_COLUMNS}
        FROM main.seeding_plans WHERE sequence>? AND (? IS NULL OR state=?)
        ORDER BY sequence LIMIT ?""", (after, value, value, limit)))


def apply_event(db, request_id, revision, event):
    """R2 never publishes VERIFIED, START_AUTHORIZED or FINISH."""
    _require_transaction(db)
    if not isinstance(event, Event):
        raise ValueError("Invalid seeding event")
    if event in (Event.VERIFIED, Event.START_AUTHORIZED, Event.FINISH):
        raise PermissionError("Qualified verification or runtime evidence required")
    if type(revision) is not int or not 0 <= revision < MAX_REVISION:
        raise ValueError("Invalid or exhausted seeding revision")
    plan = _get(db, request_id)
    if plan.revision != revision:
        raise RuntimeError("Stale seeding revision")
    following = transition(plan.state, event)
    if revision + 1 == MAX_REVISION and following not in (
            State.INTERRUPTED, State.BLOCKED, State.CANCELLED):
        raise RuntimeError("Seeding revision budget exhausted")
    db.execute("SAVEPOINT seeding_event")
    try:
        changed = db.execute("""UPDATE main.seeding_plans SET state=?,revision=?
            WHERE request_id=? AND revision=? AND state=?""",
            (following.value, revision + 1, request_id, revision, plan.state.value))
        if changed.rowcount != 1:
            raise RuntimeError("Stale seeding revision")
        db.execute("INSERT INTO main.seeding_history VALUES(?,?,?,?,?)",
                   (request_id, revision + 1, plan.state.value, event.value, following.value))
        result = _get(db, request_id)
        db.execute("RELEASE seeding_event")
        return result
    except BaseException:
        db.execute("ROLLBACK TO seeding_event")
        db.execute("RELEASE seeding_event")
        raise
