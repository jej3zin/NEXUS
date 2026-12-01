from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from nexus.agent_scheduler import run_due
from nexus.agents import AgentTasks
from nexus.guardian import Policy, RuntimeGuardian
from nexus.main import app
from nexus.schema import initialize_schema


def test_schedule_recovery_priority_and_no_duplicate_run(tmp_path, monkeypatch):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    tasks = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        "agents.run", "guardian.stop", "guardian.resume",
    })))
    monkeypatch.setattr("nexus.agent_scheduler.admit", lambda _path: None)
    monkeypatch.setattr("nexus.resources.snapshot", lambda _path: {"ram": {"available": 16 * 1024**3}})
    normal = tasks.submit("planner", "normal")["id"]
    urgent = tasks.submit("planner", "urgent")["id"]
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    due = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
    tasks.set_schedule(normal, 1, due)
    tasks.set_schedule(urgent, 3, future)
    assert not tasks.transition(urgent, "queued", "running")
    assert not tasks.transition(urgent, "queued", "running", scheduled_for=due)
    tasks.set_schedule(urgent, 3, due)
    tasks = AgentTasks(path)
    assert tasks.due_schedules() == [(urgent, due), (normal, due)]
    guardian.set_stopped(True)
    run_due(tasks, guardian, {})
    assert tasks.get(urgent)["state"] == "queued"
    guardian.set_stopped(False)
    assert tasks.pause(urgent)
    assert tasks.due_schedules() == [(normal, due)]
    assert tasks.resume(urgent)
    run_due(tasks, guardian, {})
    assert tasks.get(urgent)["state"] == "completed"
    assert tasks.get(normal)["state"] == "queued"
    assert tasks.cancel(normal)
    run_due(tasks, guardian, {})
    assert tasks.get(normal)["state"] == "cancelled"
    states = tasks.execution_evidence("planner")["events"]
    assert sum(row["task_id"] == urgent and row["state"] == "completed" for row in states) == 1


def test_authenticated_task_schedule_requires_explicit_confirmation(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        task = client.post("/api/v1/agents/tasks", json={"agent": "planner", "goal": "test"}).json()["id"]
        endpoint = f"/api/v1/agents/tasks/{task}/schedule"
        future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        body = {"priority": 3, "scheduled_at": future, "confirmed": False}
        assert client.put(endpoint, json=body).status_code == 403
        body["confirmed"] = True
        assert client.put(endpoint, json={**body, "scheduled_at": "2026-11-30T00:00:00"}).status_code == 422
        result = client.put(endpoint, json=body)
        assert result.status_code == 200
        assert result.json()["priority"] == 3
        assert result.json()["scheduled_at"] == future
        assert client.put(endpoint, json={**body, "scheduled_at": None}).json()["scheduled_at"] is None
