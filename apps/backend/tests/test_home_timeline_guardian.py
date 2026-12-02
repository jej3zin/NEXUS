from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3

from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_api import input_state
from nexus.home_timeline import recent_events
from nexus.schema import initialize_schema


def test_timeline_orders_real_instants_and_excludes_future(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    now = datetime(2026, 11, 30, 15, tzinfo=timezone.utc)
    older = (now - timedelta(hours=2)).astimezone(timezone(timedelta(hours=5)))
    newer = (now - timedelta(hours=1)).astimezone(timezone(timedelta(hours=-3)))
    with sqlite3.connect(path) as db:
        for name, date in (("older", older), ("newer", newer),
                           ("future", now + timedelta(minutes=5)),
                           ("expired", now - timedelta(days=8))):
            db.execute("INSERT INTO memories VALUES (?,?,?,?)",
                       (name, "private content", "user", date.isoformat()))
    events = [e for e in recent_events(path, now=now) if e["category"] == "memory"]
    assert [e["id"] for e in events] == ["memory:newer", "memory:older"]
    assert all(e["timestamp"].endswith("+00:00") for e in events)
    assert "private content" not in str(events)


def test_guardian_stop_resume_invalidates_previous_voice_generation(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        "voice.capture", "guardian.stop", "guardian.resume"
    })))
    initial = input_state(guardian, "voice.capture")
    assert initial["allowed"]
    assert not input_state(guardian, "voice.speak")["allowed"]
    guardian.set_stopped(True)
    assert not input_state(guardian, "voice.capture")["allowed"]
    guardian.set_stopped(False)
    resumed = input_state(guardian, "voice.capture")
    assert resumed["allowed"]
    assert resumed["epoch"] != initial["epoch"]


def test_task_timeline_groups_authoritative_transitions_and_respects_window(tmp_path):
    from nexus.agents import AgentTasks

    path = tmp_path / "nexus.db"
    initialize_schema(path)
    store = AgentTasks(path)
    task = store.submit("planner", "private objective")["id"]
    assert store.pause(task)
    now = datetime.now(timezone.utc) + timedelta(seconds=1)
    assert not [event for event in recent_events(path, now=now) if event["category"] == "task"]
    events = [event for event in recent_events(path, now=now, include_tasks=True) if event["category"] == "task"]
    assert {event["action"] for event in events} == {"queued", "paused"}
    assert {event["group"] for event in events} == {f"task:{task}"}
    assert "private objective" not in str(events)
    assert not recent_events(path, now=now, since=now, include_tasks=True)
