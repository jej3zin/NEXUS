import subprocess
import sys
import pytest
from nexus.library_catalog_lock import catalog_worker_lock
from nexus.library_catalog_session import catalog_session

@pytest.fixture
def state(tmp_path):
    path=tmp_path/"state"
    path.mkdir(mode=0o700)
    return path

def test_session(state):
    with catalog_session(state) as db:
        assert db.execute("PRAGMA user_version").fetchone()==(1,)
        with pytest.raises(RuntimeError):
            with catalog_session(state):
                pytest.fail("Concurrent session")
    with catalog_session(state) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)

def test_process_exit(state):
    code="from nexus.library_catalog_lock import catalog_worker_lock; import sys,time;\nwith catalog_worker_lock(sys.argv[1]):\n print('locked',flush=True); time.sleep(60)"
    child=subprocess.Popen([sys.executable,"-c",code,str(state)],stdout=subprocess.PIPE,text=True)
    try:
        assert child.stdout.readline().strip()=="locked"
        with pytest.raises(RuntimeError):
            with catalog_worker_lock(state):
                pytest.fail("Concurrent process")
    finally:
        child.kill()
        child.wait(timeout=5)
        child.stdout.close()
    with catalog_worker_lock(state):
        pass

def test_symlink_lock(state):
    target=state/"target"
    target.write_bytes(b"preserve")
    (state/".catalog-worker.lock").symlink_to(target)
    with pytest.raises(OSError):
        with catalog_worker_lock(state):
            pytest.fail("Unsafe lock")
    assert target.read_bytes()==b"preserve"

def test_public_directory(state):
    state.chmod(0o755)
    with pytest.raises(PermissionError):
        with catalog_worker_lock(state):
            pytest.fail("Unsafe directory")

def test_rollback(state):
    with catalog_session(state) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE temporary_change(value)")
    with catalog_session(state) as db:
        assert db.execute("SELECT name FROM sqlite_schema WHERE name='temporary_change'").fetchone() is None
