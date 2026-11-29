import sqlite3
from hashlib import sha256

import pytest

from nexus.selfdev_backup import ACTION, MAX_BYTES, inspect_snapshot, snapshot_ledger


class Guardian:
    allowed = True

    def require(self, action):
        assert action == ACTION
        if not self.allowed:
            raise PermissionError(action)


@pytest.fixture
def case():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE selfdev_proposals(id TEXT PRIMARY KEY);
        CREATE TABLE selfdev_events(id INTEGER PRIMARY KEY, proposal_id TEXT
            REFERENCES selfdev_proposals(id));
        INSERT INTO selfdev_proposals VALUES ('p');
        INSERT INTO selfdev_events VALUES (1, 'p');
    """)
    try:
        yield Guardian(), db
    finally:
        db.close()


def test_consistent_snapshot(case):
    guardian, db = case
    backup = snapshot_ledger(guardian, db)
    db.execute("INSERT INTO selfdev_proposals VALUES ('later')")
    result = inspect_snapshot(guardian, backup["data"], backup["sha256"])
    assert result["counts"] == {"selfdev_proposals": 1, "selfdev_events": 1}
    assert not result["live_database_changed"]
    assert db.execute("SELECT count(*) FROM selfdev_proposals").fetchone()[0] == 2


def test_digest_mismatch(case):
    guardian, db = case
    backup = snapshot_ledger(guardian, db)
    with pytest.raises(ValueError, match="digest mismatch"):
        inspect_snapshot(guardian, backup["data"], "0" * 64)


@pytest.mark.parametrize("data", [b"", b"x" * (MAX_BYTES + 1), bytearray(b"x")])
def test_invalid_size(case, data):
    with pytest.raises(ValueError, match="size"):
        inspect_snapshot(case[0], data, "0" * 64)


def test_wrong_database(case):
    guardian, db = case
    db.execute("DROP TABLE selfdev_events")
    with pytest.raises(ValueError, match="ledger"):
        snapshot_ledger(guardian, db)


def test_foreign_key_violation(case):
    guardian, db = case
    db.execute("INSERT INTO selfdev_events VALUES (2, 'missing')")
    db.commit()
    with pytest.raises(ValueError, match="Foreign key"):
        snapshot_ledger(guardian, db)


def test_active_transaction(case):
    guardian, db = case
    db.execute("INSERT INTO selfdev_proposals VALUES ('later')")
    with pytest.raises(ValueError, match="transaction"):
        snapshot_ledger(guardian, db)


def test_guardian_denial(case):
    guardian, db = case
    backup = snapshot_ledger(guardian, db)
    guardian.allowed = False
    with pytest.raises(PermissionError):
        snapshot_ledger(guardian, db)
    with pytest.raises(PermissionError):
        inspect_snapshot(guardian, backup["data"], backup["sha256"])


def test_malformed_database(case):
    data = b"not a database"
    with pytest.raises(sqlite3.DatabaseError):
        inspect_snapshot(case[0], data, sha256(data).hexdigest())
