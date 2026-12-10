"""Real shared Guardian/SQLite/flock tests; no systemd or GPU execution."""
from contextlib import closing, contextmanager
import multiprocessing
import sqlite3

import pytest

from nexus.developer_endurance import ACTION, EndurancePlan
from nexus.developer_endurance_ledger import record_intent, read_run
from nexus.developer_endurance_recovery import reconcile_interrupted
from nexus.guardian import Policy, RuntimeGuardian
from nexus.inference_reservation import endurance_reservation, MARKER
from nexus import developer_endurance_recovery as recovery

RUN = "d" * 32
PLAN = EndurancePlan("a" * 40, "b" * 64, "c" * 64, "pilot")
OWNER = Policy(allowed=frozenset({"guardian.stop", "guardian.resume"}))
WORKER = Policy(allowed=frozenset({"developer.execute"}),
                approval_required=frozenset({ACTION}))


@pytest.fixture
def shared(tmp_path):
    security = tmp_path / "security"
    security.mkdir(mode=0o700)
    db = security / "guardian.db"
    db.touch(mode=0o600)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("CREATE TABLE guardian_audit (id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, action TEXT NOT NULL, decision TEXT NOT NULL)")
        conn.execute("CREATE TABLE guardian_state (id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL)")
        conn.execute("INSERT INTO guardian_state VALUES (1,0)")
    owner = RuntimeGuardian(db, OWNER, shared_control=True)
    worker = RuntimeGuardian(db, WORKER, shared_control=True)
    managed = tmp_path / "managed"
    (managed / "endurance/ledger").mkdir(parents=True, mode=0o700)
    managed.chmod(0o700)
    (managed / "endurance").chmod(0o700)
    record_intent(managed, RUN, PLAN)
    with endurance_reservation(managed, RUN):
        pass
    return managed, owner, worker


@pytest.mark.parametrize("resume", [False, True])
def test_stop_revokes_recovery_publication(shared, monkeypatch, resume):
    managed, owner, worker = shared
    epoch = worker.epoch
    monkeypatch.setattr(recovery, "verify_quiescent", lambda *a, **kw: True)

    @contextmanager
    def publication():
        owner.set_stopped(True)
        if resume:
            owner.set_stopped(False)
        with worker.authorized_publication(epoch, ("developer.execute",)):
            yield

    with pytest.raises(PermissionError):
        reconcile_interrupted(managed, RUN, publication=publication)
    assert (managed / MARKER).exists()
    assert read_run(managed, RUN)["terminal"] is None


def _stop_worker(db, ready, go, attempting, done):
    owner = RuntimeGuardian(db, OWNER, shared_control=True)
    ready.set()
    if not go.wait(5):
        raise RuntimeError("Test synchronization timed out")
    attempting.set()
    owner.set_stopped(True)
    done.set()


def test_shared_stop_waits_for_short_recovery_publication(shared, monkeypatch):
    managed, _, worker = shared
    epoch = worker.epoch
    ctx = multiprocessing.get_context("spawn")
    ready, go, attempting, done = (ctx.Event() for _ in range(4))
    process = ctx.Process(target=_stop_worker,
                          args=(worker.path, ready, go, attempting, done))
    monkeypatch.setattr(recovery, "verify_quiescent", lambda *a, **kw: True)
    process.start()
    try:
        assert ready.wait(5)

        @contextmanager
        def publication():
            with worker.authorized_publication(epoch, ("developer.execute",)):
                go.set()
                assert attempting.wait(0.5)
                assert not done.wait(0.05)
                assert not worker.status()["stopped"]
                yield
                assert not (managed / MARKER).exists()
                assert read_run(managed, RUN)["terminal"]["state"] == "interrupted"
                assert not done.is_set()

        reconcile_interrupted(managed, RUN, publication=publication)
        assert done.wait(5)
        process.join(5)
        assert process.exitcode == 0
        assert worker.status()["stopped"]
        with pytest.raises(PermissionError):
            with worker.authorized_publication(epoch, ("developer.execute",)):
                pytest.fail("Revoked publication accepted")
    finally:
        if process.is_alive():
            process.terminate()
        process.join(5)


def test_guardian_g6_approval_is_scope_bound_and_one_use(shared):
    _, _, worker = shared
    consumer = "developer.endurance"
    wrong = worker.approve(ACTION, "different", consumer=consumer)
    with pytest.raises(PermissionError):
        worker.require(ACTION, scope=PLAN.scope(), approval=wrong, consumer=consumer)
    valid = worker.approve(ACTION, PLAN.scope(), consumer=consumer)
    worker.require(ACTION, scope=PLAN.scope(), approval=valid, consumer=consumer)
    with pytest.raises(PermissionError):
        worker.require(ACTION, scope=PLAN.scope(), approval=valid, consumer=consumer)
