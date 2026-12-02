"""Atomic public-key replacement, exclusively for a trusted human controller.

The controller must independently authorize the operation, verify possession and
safe storage of the replacement key, and maintain the external revision floor.
No private-key access, enrollment API, automatic rotation or signing is provided.
"""
from datetime import datetime
import sqlite3

from nexus.spectral_registry import MAX_EVENTS, snapshot
from nexus.spectral_trust import MAX_BINDINGS, PublicBinding, _utc


def rotate_binding(db: sqlite3.Connection, previous: PublicBinding, replacement: PublicBinding,
                   *, expected_revision: int, observed_at: datetime) -> int:
    """Revoke the old binding and enroll a fresh one in a single transaction."""
    if (type(previous) is not PublicBinding or type(replacement) is not PublicBinding
            or previous.revoked or replacement.revoked
            or previous.instance_id != replacement.instance_id
            or previous.key_sha256 == replacement.key_sha256):
        raise ValueError("Invalid rotation bindings")
    if type(expected_revision) is not int or expected_revision < 0 or db.in_transaction:
        raise ValueError("Invalid revision or active transaction")
    instant = _utc(observed_at)
    db.execute("BEGIN IMMEDIATE")
    try:
        revision, state = snapshot(db, minimum_revision=expected_revision)
        if (revision != expected_revision or instant < state.observed_at
                or revision + 2 > MAX_EVENTS or len(state.bindings) >= MAX_BINDINGS):
            raise ValueError("Registry revision, time or capacity conflict")
        bindings = {b.key_sha256: b for b in state.bindings}
        if bindings.get(previous.key_sha256) != previous or replacement.key_sha256 in bindings:
            raise ValueError("Previous key inactive or replacement already recorded")
        for offset, operation, binding in ((1, "revoke", previous), (2, "enroll", replacement)):
            db.execute("INSERT INTO spectral_public_events VALUES (?,?,?,?,?)",
                       (revision + offset, operation, binding.key_sha256,
                        binding.instance_id, instant.isoformat()))
        # Check the complete projection before committing either event.
        snapshot(db, minimum_revision=revision + 2)
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return revision + 2
