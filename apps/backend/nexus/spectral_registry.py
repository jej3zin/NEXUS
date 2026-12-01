"""Local public identity journal. Only a trusted human controller may call writers.

No API, automatic enrollment, private keys, or independent rollback anchor.
The caller supplies a dedicated trusted SQLite connection and revision floor.
"""
from datetime import datetime, timezone
import sqlite3

from nexus.spectral_trust import MAX_BINDINGS, PublicBinding, TrustSnapshot, _utc

MAX_EVENTS = 2 * MAX_BINDINGS
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def initialize(db: sqlite3.Connection) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS spectral_public_events (
        revision INTEGER PRIMARY KEY, operation TEXT NOT NULL,
        fingerprint TEXT NOT NULL, instance_id TEXT NOT NULL, observed_at TEXT NOT NULL
    )""")


def _read(db):
    rows = db.execute("SELECT revision,operation,fingerprint,instance_id,observed_at "
                      "FROM spectral_public_events ORDER BY revision LIMIT ?", (MAX_EVENTS + 1,)).fetchall()
    if len(rows) > MAX_EVENTS:
        raise ValueError("Registry capacity exceeded")
    bindings = {}
    observed = EPOCH
    for expected, (revision, operation, fingerprint, instance, stamp) in enumerate(rows, 1):
        instant = _utc(datetime.fromisoformat(stamp))
        if revision != expected or instant < observed:
            raise ValueError("Invalid registry history")
        old = bindings.get(fingerprint)
        if operation == "enroll" and old is None and len(bindings) < MAX_BINDINGS:
            bindings[fingerprint] = PublicBinding(fingerprint, instance)
        elif operation == "revoke" and old is not None and not old.revoked and old.instance_id == instance:
            bindings[fingerprint] = PublicBinding(fingerprint, instance, True)
        else:
            raise ValueError("Invalid registry transition")
        observed = instant
    return len(rows), TrustSnapshot(observed, tuple(bindings.values()))


def snapshot(db: sqlite3.Connection, *, minimum_revision: int) -> tuple[int, TrustSnapshot]:
    if type(minimum_revision) is not int or minimum_revision < 0:
        raise ValueError("Invalid revision floor")
    revision, state = _read(db)
    if revision < minimum_revision:
        raise ValueError("Registry older than independent revision floor")
    return revision, state


def append_operator_event(db: sqlite3.Connection, operation: str, binding: PublicBinding,
                          *, expected_revision: int, observed_at: datetime) -> int:
    """Trusted-controller primitive, not an authorization check; no public endpoint."""
    if type(binding) is not PublicBinding or binding.revoked or operation not in {"enroll", "revoke"}:
        raise ValueError("Invalid operator event")
    if type(expected_revision) is not int or expected_revision < 0 or db.in_transaction:
        raise ValueError("Invalid revision or active transaction")
    instant = _utc(observed_at)
    db.execute("BEGIN IMMEDIATE")
    try:
        revision, state = snapshot(db, minimum_revision=expected_revision)
        if revision != expected_revision or instant < state.observed_at or revision >= MAX_EVENTS:
            raise ValueError("Registry revision, time or capacity conflict")
        existing = next((b for b in state.bindings if b.key_sha256 == binding.key_sha256), None)
        if operation == "enroll":
            if existing is not None or len(state.bindings) >= MAX_BINDINGS:
                raise ValueError("Key already recorded or capacity exceeded")
        elif existing is None or existing.revoked or existing.instance_id != binding.instance_id:
            raise ValueError("Unknown, revoked or mismatched key")
        db.execute("INSERT INTO spectral_public_events VALUES (?,?,?,?,?)",
                   (revision + 1, operation, binding.key_sha256, binding.instance_id, instant.isoformat()))
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return revision + 1
