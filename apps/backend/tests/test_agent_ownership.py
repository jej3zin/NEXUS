"""Exercise queue ownership with disposable stores and real process lifetimes."""
from contextlib import closing
from hashlib import sha256
import multiprocessing
import os
import sqlite3
from unittest.mock import patch

import pytest

from nexus.agents import AgentTasks
from nexus.guardian import Policy, RuntimeGuardian
from nexus.dot_dispatch import binding_for

POLICY = Policy(frozenset({"agents.run", "guardian.stop", "guardian.resume"}))


def _dot(store, guardian):
    goal = "Synthetic proposal"
    receipt = dict(agent="reviewer", provider="ollama", model="test:local@"+"a"*64,
                   skill=None, goal_sha256=sha256(goal.encode()).hexdigest(),
                   agent_revision=0, model_revision=1, guardian_epoch=guardian.epoch)
    binding = binding_for(guardian, receipt, "b"*32)
    return store.submit_dot("reviewer", goal, binding)["id"], binding["review_id"]


def _child(path, channel):
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, POLICY)
    task = store.submit("planner","Synthetic plan")["id"]
    dot, review = _dot(store, guardian)
    original = store.advisory

    def wait(agent, goal):
        channel.send((task, dot, review))
        if not channel.poll(30):
            raise RuntimeError("Test supervisor unavailable")
        channel.recv()
        return original(agent, goal)

    with patch.object(store, "advisory", side_effect=wait), patch(
            "nexus.resources.snapshot", return_value={"ram":{"available": 2**30}}):
        try:
            store.run(task, guardian)
        except PermissionError:
            channel.send("denied")
        else:
            channel.send("completed")
    store.transition(dot, "queued", "interrupted")
    store.close()


@pytest.mark.parametrize("scenario", ["finish", "cancel", "crash"])
def test_process_owner_and_live_peer(tmp_path, scenario):
    path = tmp_path / "fixture.db"
    path.touch()
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    worker = ctx.Process(target=_child, args=(path, child))
    worker.start()
    child.close()
    try:
        assert parent.poll(20)
        task, dot, review = parent.recv()
        peer = AgentTasks(path)
        assert peer.get(task)["state"] == "running"
        assert peer.get(dot)["state"] == "queued"
        assert not peer.transition(task, "running", "completed", "Other owner")
        assert not peer.transition(task, "running", "failed")
        assert not peer.transition(dot, "queued", "running", dot_review=review)
        assert peer.get(task)["result"] is None
        other = peer.submit("planner", "Concurrent work")["id"]
        assert peer.transition(other, "queued", "running")
        if scenario == "crash":
            worker.kill()
        else:
            if scenario == "cancel":
                assert peer.cancel(task)
            parent.send("release")
            assert parent.poll(20)
            assert parent.recv() == ("denied" if scenario == "cancel" else "completed")
        worker.join(20)
        assert not worker.is_alive()
        assert (worker.exitcode != 0) == (scenario == "crash")
    finally:
        parent.close()
        if worker.is_alive():
            worker.kill()
            worker.join(10)
        worker.close()
    assert peer.recover_abandoned() == (2 if scenario == "crash" else 0)
    assert peer.recover_abandoned() == 0
    reopened = AgentTasks(path)
    expected = {"cancel":"cancelled", "crash":"interrupted", "finish":"completed"}[scenario]
    assert reopened.get(task)["state"] == expected
    assert (reopened.get(task)["result"] is not None) == (scenario == "finish")
    assert reopened.get(dot)["state"] == "interrupted"
    assert not reopened.resume(dot)
    assert reopened.get(other)["state"] == "running"
    assert peer.transition(other,"running","completed","Independent")
    if scenario == "crash":
        with closing(peer.connect()) as db:
            for key in (task, dot):
                assert db.execute("SELECT count(*) FROM agent_execution_events WHERE task_id=? AND state='interrupted'",
                                  (key,)).fetchone()[0] == 1


def test_active_dot_reopen_does_not_steal_publication(tmp_path):
    path = tmp_path / "fixture.db"
    path.touch()
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, POLICY)
    task, review = _dot(store, guardian)
    assert store.transition(task, "queued", "running", dot_review=review)
    peer = AgentTasks(path)
    assert peer.get(task)["state"] == "running"
    assert not peer.transition(task, "running", "completed", "Foreign", dot_review=review)
    assert store.transition(task, "running", "completed", "Owner", dot_review=review)
    assert peer.get(task)["result"] == "Owner"
    assert not store.transition(task, "running", "completed", "Duplicate", dot_review=review)
    assert peer.recover_abandoned() == 0


def test_pause_and_stop_are_controls_not_transfers(tmp_path):
    path = tmp_path / "fixture.db"
    path.touch()
    store = AgentTasks(path)
    task = store.submit("planner","Synthetic plan")["id"]
    assert store.transition(task, "queued", "running")
    peer = AgentTasks(path)
    assert peer.pause(task)
    assert peer.recover_abandoned() == 0
    assert not store.transition(task, "running", "completed", "Late")
    assert store.transition(task, "pausing", "paused")
    assert peer.resume(task)
    assert peer.transition(task, "queued", "running")
    store.controls.set("agent", "planner", False)
    assert store.recover_abandoned() == 0
    assert peer.get(task)["state"] == "stopping"
    assert peer.transition(task, "stopping", "interrupted")
    assert store.get(task)["result"] is None


def test_new_submission_reclaims_only_abandoned_work(tmp_path):
    path = tmp_path / "fixture.db"
    path.touch()
    store = AgentTasks(path)
    peer = AgentTasks(path)
    ordinary = store.submit("planner","Queue")["id"]
    paused = store.submit("planner","Pause")["id"]
    assert store.pause(paused)
    task = store.submit("planner","Abandon")["id"]
    assert store.transition(task, "queued", "running")
    store.close()
    store.close()
    with pytest.raises(PermissionError):
        store.transition(task, "running", "completed", "Closed")
    peer.submit("archivist","Check")
    assert peer.get(task)["state"] == "interrupted"
    assert peer.get(ordinary)["state"] == "queued"
    assert peer.get(paused)["state"] == "paused"
    assert not peer.transition(task, "interrupted", "running")


def test_failed_transition_rolls_back_lock_and_task(tmp_path):
    path = tmp_path / "fixture.db"
    path.touch()
    store = AgentTasks(path)
    task = store.submit("planner","Rollback")["id"]
    with closing(store.connect()) as db, db:
        db.execute("""CREATE TRIGGER reject_claim BEFORE UPDATE ON agent_tasks
                      BEGIN SELECT RAISE(ABORT, 'Synthetic failure'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        store.transition(task, "queued", "running")
    with closing(store.connect()) as db, db:
        db.execute("DROP TRIGGER reject_claim")
    peer = AgentTasks(path)
    assert peer.transition(task, "queued", "running")
    assert peer.transition(task, "running", "completed", "Recovered")
    if os.name == "posix":
        assert not list(tmp_path.glob("*.agent-*"))


@pytest.mark.skipif(os.name != "posix", reason="POSIX ownership and link semantics")
def test_lock_alias_and_unexpected_content_fail_closed(tmp_path):
    path = tmp_path / "fixture.db"
    path.touch()
    alias = tmp_path / "alias.db"
    alias.symlink_to(path)
    store = AgentTasks(alias)
    task = store.submit("planner","Fixture")["id"]
    lock = store._owner.file(task)
    assert store.transition(task, "queued", "running")
    assert AgentTasks(path).get(task)["state"] == "running"
    lock.unlink()
    lock.write_text("Unrelated content")
    lock.chmod(0o600)
    with pytest.raises(PermissionError):
        store.transition(task, "running", "completed", "Late")
    with pytest.raises(PermissionError):
        AgentTasks(path)
    store.close()
    assert lock.read_text() == "Unrelated content"
    assert store.get(task)["result"] is None


def test_executor_failure_cannot_keep_a_dead_claim_locked(tmp_path):
    path = tmp_path / "fixture.db"
    path.touch()
    store = AgentTasks(path)
    peer = AgentTasks(path)
    task = store.submit("planner", "Synthetic error")["id"]
    guardian = RuntimeGuardian(path, POLICY)
    with closing(store.connect()) as db, db:
        db.execute("""CREATE TRIGGER reject_final BEFORE UPDATE ON agent_tasks
                      WHEN NEW.state IN ('completed','failed')
                      BEGIN SELECT RAISE(ABORT, 'Synthetic failure'); END""")
    with patch("nexus.resources.snapshot", return_value={"ram":{"available": 2**30}}):
        with pytest.raises(sqlite3.IntegrityError, match="Synthetic failure"):
            store.run(task, guardian)
    assert peer.recover_abandoned() == 1
    assert peer.get(task)["state"] == "interrupted"
    assert peer.get(task)["result"] is None
