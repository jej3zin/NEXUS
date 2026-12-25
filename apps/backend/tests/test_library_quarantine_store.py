import sqlite3
import pytest
from nexus.library_quarantine_store import initialize, register, apply_event
from nexus.library_quarantine_state import State, Event

@pytest.fixture
def db(tmp_path):
    conn=sqlite3.connect(tmp_path/"quarantine.db")
    initialize(conn)
    try:
        yield conn
    finally:
        conn.close()

def item(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        return register(db,"a"*64,10,"fixture")

def test_history(db):
    key=item(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        assert apply_event(db,key,0,Event.START_SCAN)==(State.SCANNING,1)
        assert apply_event(db,key,1,Event.SCAN_CLEAN)==(State.CLEAN,2)
    assert db.execute("SELECT revision,event FROM quarantine_history ORDER BY revision").fetchall()==[(1,"start_scan"),(2,"scan_clean")]

def test_stale_revision(db):
    key=item(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        apply_event(db,key,0,Event.START_SCAN)
        with pytest.raises(RuntimeError):
            apply_event(db,key,0,Event.START_SCAN)

def test_denied_release(db):
    key=item(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(PermissionError):
            apply_event(db,key,0,Event.RELEASE)
    assert db.execute("SELECT state,revision FROM quarantine_items").fetchone()==("pending",0)

def test_rollback(db):
    key=item(db)
    db.execute("BEGIN IMMEDIATE")
    apply_event(db,key,0,Event.START_SCAN)
    db.rollback()
    assert db.execute("SELECT state,revision FROM quarantine_items").fetchone()==("pending",0)
    assert db.execute("SELECT count(*) FROM quarantine_history").fetchone()==(0,)

def test_history_failure_atomic(db):
    key=item(db)
    db.execute("CREATE TRIGGER reject_history BEFORE INSERT ON quarantine_history BEGIN SELECT RAISE(ABORT,'reject'); END")
    with db:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.IntegrityError):
            apply_event(db,key,0,Event.START_SCAN)
    assert db.execute("SELECT state,revision FROM quarantine_items").fetchone()==("pending",0)

@pytest.mark.parametrize("digest,size,source",[("bad",1,"fixture"),("a"*64,-1,"fixture"),("a"*64,True,"fixture"),("a"*64,1,""),("a"*64,1,"bad\nref")])
def test_invalid_metadata(db,digest,size,source):
    with db:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(ValueError):
            register(db,digest,size,source)

def test_requires_transaction(db):
    with pytest.raises(RuntimeError):
        register(db,"a"*64,1,"fixture")

def test_reopen(db):
    key=item(db)
    path=db.execute("PRAGMA database_list").fetchone()[2]
    with sqlite3.connect(path) as other:
        initialize(other)
        assert other.execute("SELECT id FROM quarantine_items").fetchone()==(key,)
