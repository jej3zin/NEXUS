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
