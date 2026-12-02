from datetime import datetime, timedelta, timezone
import sqlite3
from contextlib import closing

import pytest

from nexus.spectral_registry import append_operator_event, initialize, snapshot
from nexus.spectral_trust import PublicBinding

NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
KEY = PublicBinding("0" * 64, "12345678-1234-4234-8234-123456789abc")
OTHER = PublicBinding("0" * 64, "12345678-1234-4234-8234-123456789abd")


def append(db, operation="enroll", binding=KEY, revision=0, instant=NOW):
    return append_operator_event(db, operation, binding, expected_revision=revision, observed_at=instant)


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as connection:
        initialize(connection)
        yield connection


def test_empty(db):
    revision, state = snapshot(db, minimum_revision=0)
    assert revision == 0 and not state.bindings
    assert state.observed_at.year == 1970


def test_persistence(tmp_path):
    path = tmp_path / "registry.db"
    with closing(sqlite3.connect(path)) as connection:
        initialize(connection)
        assert append(connection) == 1
    with closing(sqlite3.connect(path)) as connection:
        revision, state = snapshot(connection, minimum_revision=1)
        assert revision == 1 and state.bindings == (KEY,) and state.observed_at == NOW
        assert append(connection, "revoke", revision=1, instant=NOW + timedelta(seconds=1)) == 2
    with closing(sqlite3.connect(path)) as connection:
        revision, state = snapshot(connection, minimum_revision=2)
        assert revision == 2 and state.bindings[0].revoked


@pytest.mark.parametrize("operation,binding,revision,instant", [
    ("enroll", KEY, 1, NOW), ("enroll", OTHER, 1, NOW),
    ("revoke", OTHER, 1, NOW), ("revoke", KEY, 0, NOW),
    ("revoke", KEY, 2, NOW), ("revoke", KEY, 1, NOW - timedelta(seconds=1)),
    ("revoke", KEY, 1, NOW.replace(tzinfo=None)), ("invalid", KEY, 1, NOW),
])
def test_rejected_transition_leaves_state(db, operation, binding, revision, instant):
    append(db)
    with pytest.raises(ValueError):
        append(db, operation, binding, revision, instant)
    assert snapshot(db, minimum_revision=1)[1].bindings == (KEY,)


def test_revocation_irreversible(db):
    append(db)
    append(db, "revoke", revision=1)
    for operation in ("enroll", "revoke"):
        with pytest.raises(ValueError):
            append(db, operation, revision=2)
    assert snapshot(db, minimum_revision=2)[1].bindings[0].revoked


def test_rollback_floor(db):
    append(db)
    with pytest.raises(ValueError):
        snapshot(db, minimum_revision=2)


def test_invalid_history(db):
    append(db)
    db.execute("UPDATE spectral_public_events SET revision=2")
    db.commit()
    with pytest.raises(ValueError):
        snapshot(db, minimum_revision=0)


def test_active_transaction_untouched(db):
    db.execute("BEGIN")
    with pytest.raises(ValueError):
        append(db)
    assert db.in_transaction
    db.rollback()
