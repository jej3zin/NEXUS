import sqlite3
import pytest
from nexus.library_catalog import initialize

def test_active_transaction_preserved():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE unrelated(value INTEGER)")
        db.execute("INSERT INTO unrelated VALUES(42)")
        with pytest.raises(RuntimeError):
            initialize(db)
        assert db.in_transaction
        assert db.execute("SELECT value FROM unrelated").fetchone()==(42,)
        db.rollback()
        assert db.execute("SELECT value FROM unrelated").fetchall()==[]

def test_missing_table():
    with sqlite3.connect(":memory:") as db:
        db.execute("PRAGMA user_version=1")
        with pytest.raises(ValueError):
            initialize(db)

def test_missing_index():
    with sqlite3.connect(":memory:") as db:
        initialize(db)
        db.execute("DROP INDEX catalog_content")
        with pytest.raises(ValueError):
            initialize(db)

def test_wrong_index():
    with sqlite3.connect(":memory:") as db:
        initialize(db)
        db.execute("DROP INDEX catalog_content")
        db.execute("CREATE INDEX catalog_content ON catalog_locations(size,sha256)")
        with pytest.raises(ValueError):
            initialize(db)

def test_valid_reopen():
    with sqlite3.connect(":memory:") as db:
        initialize(db)
        initialize(db)
        assert not db.in_transaction
