import sqlite3
import pytest
from nexus.agents import AgentTasks

def test_restart(tmp_path):
    path=tmp_path/"tasks.db"
    sqlite3.connect(path).close()
    tasks=AgentTasks(path)
    task=tasks.submit("planner","objective")["id"]
    assert tasks.transition(task,"queued","running")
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
