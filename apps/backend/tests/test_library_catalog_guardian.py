import sqlite3
import pytest
from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_catalog_guardian as gate
from nexus import library_catalog as catalog
from nexus import library_catalog_progress as progress
from nexus.library_inventory import InventoryEntry
from nexus.library_hash import HashResult

ACTIONS = {gate.SCAN, gate.HASH, gate.PUBLISH}
DIGEST = "a"*64
ENTRY = InventoryEntry(b"file", 3, 1, 2, 3)

@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    catalog.initialize(connection)
    progress.initialize_progress(connection)
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        progress.start_scan(connection, "A")
    yield connection
    connection.close()

def guardian(tmp_path, actions=ACTIONS):
    return RuntimeGuardian(tmp_path / "guardian.sqlite",
        Policy(allowed=frozenset(set(actions) | {"guardian.stop", "guardian.resume"})))

def run(g, db, **kwargs):
    return gate.guarded_hash_batch(g, db, "A", "/mnt/library", 1,
        kwargs.pop("entries", [ENTRY]), cancelled=kwargs.pop("cancelled", lambda: False),
        max_bytes=kwargs.pop("max_bytes", 3), **kwargs)

def empty(db):
    assert catalog.duplicate_candidates(db, DIGEST, 3) == []
    assert progress.read_progress(db, "A") == (1, "running", 0)

def test_allowed(tmp_path, db, monkeypatch):
    g = guardian(tmp_path)
    monkeypatch.setattr(gate, "verified_hash", lambda *a, **kw: HashResult("complete", DIGEST, 3))
    assert run(g, db) == 1
    assert catalog.duplicate_candidates(db, DIGEST, 3) == [("A", b"file")]
    assert progress.read_progress(db, "A") == (1, "running", 1)

@pytest.mark.parametrize("missing", sorted(ACTIONS))
def test_denied(tmp_path, db, monkeypatch, missing):
    g = guardian(tmp_path, ACTIONS - {missing})
    monkeypatch.setattr(gate, "verified_hash", lambda *a, **kw: pytest.fail("Unauthorized read"))
    with pytest.raises(PermissionError):
        run(g, db)
    empty(db)

@pytest.mark.parametrize("resume", [False, True])
def test_revocation(tmp_path, db, monkeypatch, resume):
    g = guardian(tmp_path)
    def revoke(*a, **kw):
        g.set_stopped(True)
        if resume:
            g.set_stopped(False)
        return HashResult("complete", DIGEST, 3)
    monkeypatch.setattr(gate, "verified_hash", revoke)
    with pytest.raises(PermissionError):
        run(g, db)
    empty(db)

def test_cancelled(tmp_path, db, monkeypatch):
    g = guardian(tmp_path)
    monkeypatch.setattr(gate, "verified_hash", lambda *a, **kw: pytest.fail("Cancelled read"))
    with pytest.raises(PermissionError):
        run(g, db, cancelled=lambda: True)
    empty(db)

def test_failed_second_hash(tmp_path, db, monkeypatch):
    g = guardian(tmp_path)
    results = iter([HashResult("complete", DIGEST, 3), HashResult("changed")])
    monkeypatch.setattr(gate, "verified_hash", lambda *a, **kw: next(results))
    with pytest.raises(RuntimeError):
        run(g, db, entries=[ENTRY, ENTRY], max_bytes=6)
    empty(db)

def test_scan_denied(tmp_path, monkeypatch):
    g = guardian(tmp_path, set())
    monkeypatch.setattr(gate, "scan_volume", lambda *a, **kw: pytest.fail("Unauthorized scan"))
    with pytest.raises(PermissionError):
        gate.guarded_scan(g, "A", "/mnt/library", cancelled=lambda: False)


def test_batch_deadline(tmp_path, db, monkeypatch):
    g = guardian(tmp_path)
    clock = [0]
    monkeypatch.setattr(gate, "monotonic", lambda: clock[0])
    def slow(*a, **kw):
        clock[0] = 61
        return HashResult("complete", DIGEST, 3)
    monkeypatch.setattr(gate, "verified_hash", slow)
    with pytest.raises(PermissionError):
        run(g, db)
    empty(db)

def test_remaining_byte_budget(tmp_path, db, monkeypatch):
    g = guardian(tmp_path)
    budgets = []
    def read(*a, **kw):
        budgets.append(kw["max_bytes"])
        return HashResult("complete", DIGEST, 3) if kw["max_bytes"] >= 3 else HashResult("byte_limit")
    monkeypatch.setattr(gate, "verified_hash", read)
    with pytest.raises(RuntimeError):
        run(g, db, entries=[ENTRY, ENTRY], max_bytes=5)
    assert budgets == [5, 2]
    empty(db)

@pytest.mark.parametrize("kwargs", [{"batch_timeout_seconds": 0}, {"batch_timeout_seconds": 301},
    {"batch_timeout_seconds": True}, {"timeout_seconds": 0}, {"max_bytes": -1}])
def test_invalid_resource_budget(tmp_path, db, monkeypatch, kwargs):
    g = guardian(tmp_path)
    monkeypatch.setattr(gate, "verified_hash", lambda *a, **kw: pytest.fail("Invalid budget read"))
    with pytest.raises(ValueError):
        run(g, db, **kwargs)
    empty(db)
