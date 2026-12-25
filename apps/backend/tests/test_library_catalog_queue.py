import sqlite3
from dataclasses import replace
import pytest
from nexus import library_catalog as catalog
from nexus import library_catalog_progress as progress
from nexus import library_catalog_queue as queue
from nexus.library_catalog_queue_batch import publish_queued_batch
from nexus.library_inventory import InventoryEntry

A=InventoryEntry(b"a",3,1,2,3)
B=replace(A,path=b"b")
HASH="a"*64

@pytest.fixture
def db(tmp_path):
    connection=sqlite3.connect(tmp_path/"catalog.db")
    catalog.initialize(connection)
    progress.initialize_progress(connection)
    queue.initialize_queue(connection)
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        progress.start_scan(connection,"A")
        queue.stage_entries(connection,"A",1,[B,A])
    yield connection
    connection.close()

def test_order_and_limit(db):
    assert queue.pending_entries(db,"A",1,limit=1)==(A,)
    assert queue.pending_entries(db,"A",1)==(A,B)

def test_restart(db):
    other=sqlite3.connect(db.execute("PRAGMA database_list").fetchone()[2])
    try:
        assert queue.pending_entries(other,"A",1)==(A,B)
    finally:
        other.close()

def test_publish(db):
    assert publish_queued_batch(db,"A",1,[(A,HASH)])==1
    assert queue.pending_entries(db,"A",1)==(B,)
    assert catalog.duplicate_candidates(db,HASH,3)==[("A",b"a")]
    assert progress.read_progress(db,"A")== (1,"running",1)

@pytest.mark.parametrize("second", [(B,None),(B,"bad"),(replace(B,size=4),HASH),(A,HASH)])
def test_rollback(db,second):
    with pytest.raises((ValueError,RuntimeError)):
        publish_queued_batch(db,"A",1,[(A,HASH),second])
    assert queue.pending_entries(db,"A",1)==(A,B)
    assert catalog.duplicate_candidates(db,HASH,3)==[]
    assert progress.read_progress(db,"A")== (1,"running",0)

def test_stale_generation(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        progress.start_scan(db,"A")
    with pytest.raises(RuntimeError):
        queue.pending_entries(db,"A",1)
    assert queue.pending_entries(db,"A",2)==()

def test_restage(db):
    changed=replace(A,size=5)
    with db:
        db.execute("BEGIN IMMEDIATE")
        queue.stage_entries(db,"A",1,[changed])
    assert queue.pending_entries(db,"A",1)==(changed,B)

def test_other_volume(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        progress.start_scan(db,"B")
    assert queue.pending_entries(db,"B",1)==()

def test_transaction_required(db):
    with pytest.raises(RuntimeError):
        queue.stage_entries(db,"A",1,[A])
