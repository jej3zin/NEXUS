from contextlib import closing
from datetime import datetime, timedelta, timezone
import sqlite3

import pytest

from nexus.spectral_registry import append_operator_event, initialize, snapshot
from nexus.spectral_rotation import rotate_binding
from nexus.spectral_trust import PublicBinding

NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
ID = "12345678-1234-4234-8234-123456789abc"
OTHER = "12345678-1234-4234-8234-123456789abd"
OLD = PublicBinding("1" * 64, ID)
NEW = PublicBinding("2" * 64, ID)


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as connection:
        initialize(connection)
        append_operator_event(connection, "enroll", OLD, expected_revision=0, observed_at=NOW)
        yield connection


def rotate(db, old=OLD, new=NEW, rev=1, instant=NOW):
    return rotate_binding(db, old, new, expected_revision=rev, observed_at=instant)


def test_rotation_preserves_identity_and_revokes_previous(db):
    assert rotate(db) == 3
    revision, state = snapshot(db, minimum_revision=3)
    assert revision == 3
    assert state.bindings == (PublicBinding(OLD.key_sha256, ID, True), NEW)
    assert db.execute("SELECT operation FROM spectral_public_events ORDER BY revision").fetchall() == [
        ("enroll",), ("revoke",), ("enroll",)]


@pytest.mark.parametrize("old,new,rev,instant", [
    (OLD, OLD, 1, NOW),
    (OLD, PublicBinding(NEW.key_sha256, OTHER), 1, NOW),
    (PublicBinding("3" * 64, ID), NEW, 1, NOW),
    (OLD, PublicBinding(NEW.key_sha256, ID, True), 1, NOW),
    (PublicBinding(OLD.key_sha256, ID, True), NEW, 1, NOW),
    (OLD, NEW, 0, NOW),
    (OLD, NEW, 2, NOW),
    (OLD, NEW, 1, NOW - timedelta(seconds=1)),
    (OLD, NEW, 1, NOW.replace(tzinfo=None)),
])
def test_invalid_rotation_preserves_registry(db, old, new, rev, instant):
    with pytest.raises(ValueError):
        rotate(db, old, new, rev, instant)
    assert snapshot(db, minimum_revision=1)[1].bindings == (OLD,)


def test_revoked_fingerprint_cannot_return(db):
    rotate(db)
    with pytest.raises(ValueError):
        rotate(db, NEW, OLD, 3)
    assert snapshot(db, minimum_revision=3)[1].bindings[0].revoked


def test_second_insert_failure_rolls_back_first(db):
    db.execute("CREATE TRIGGER reject_replacement BEFORE INSERT ON spectral_public_events "
               "WHEN NEW.revision=3 BEGIN SELECT RAISE(ABORT, 'simulated failure'); END")
    with pytest.raises(sqlite3.IntegrityError):
        rotate(db)
    revision, state = snapshot(db, minimum_revision=1)
    assert revision == 1 and state.bindings == (OLD,)
    assert not db.in_transaction


def test_rotation_persists_after_reopen(tmp_path):
    path = tmp_path / "registry.db"
    with closing(sqlite3.connect(path)) as db:
        initialize(db)
        append_operator_event(db, "enroll", OLD, expected_revision=0, observed_at=NOW)
        rotate(db)
    with closing(sqlite3.connect(path)) as db:
        revision, state = snapshot(db, minimum_revision=3)
        assert revision == 3 and state.bindings[0].revoked and state.bindings[1] == NEW


def test_existing_transaction_is_not_rolled_back(db):
    db.execute("BEGIN")
    with pytest.raises(ValueError):
        rotate(db)
    assert db.in_transaction
    db.rollback()
