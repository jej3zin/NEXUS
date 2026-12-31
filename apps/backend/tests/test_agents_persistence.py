import sqlite3
import pytest
from nexus.agents import AgentTasks

def test_restart(tmp_path):
    path=tmp_path/"tasks.db"
    sqlite3.connect(path).close()
    tasks=AgentTasks(path)
    task=tasks.submit("planner","objective")["id"]
    assert tasks.transition(task,"queued","running")
    # A second observer is not a restart. Only closing the original owner
    # makes this running task eligible for interruption on reopen.
    observer=AgentTasks(path)
    assert observer.get(task)["state"]=="running"
    assert not observer.transition(task,"running","completed","Foreign result")
    tasks.close()
    reopened=AgentTasks(path)
    assert reopened.get(task)["state"]=="interrupted"
    assert not reopened.transition(task,"queued","running")

def test_queue_limit(tmp_path):
    path=tmp_path/"tasks.db"
    sqlite3.connect(path).close()
    tasks=AgentTasks(path)
    for _ in range(100):
        tasks.submit("planner","objective")
    with pytest.raises(ValueError):
        tasks.submit("planner","overflow")


def test_concurrent_claim_only_one_winner(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / "claims.db"
    sqlite3.connect(path).close()

    tasks = AgentTasks(path)
    task = tasks.submit("planner", "Exclusive claim")["id"]
    barrier = Barrier(2)

    def claim():
        barrier.wait(timeout=5)
        return tasks.transition(task, "queued", "running")

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(claim) for _ in range(2)]
        results = [future.result(timeout=10) for future in futures]

    assert sorted(results) == [False, True]
    assert tasks.get(task)["state"] == "running"
