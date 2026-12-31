"""R9 acceptance probes. Disposable SQLite files, no inference or real scheduler."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import multiprocessing
import os
import sqlite3
from unittest.mock import patch

import pytest

from nexus.agenda_scheduler import claim_due
from nexus.agents import AgentTasks
from nexus.autonomy_preview import Approval, AutonomyPreview, append_revision, read_revision
from nexus.guardian import Policy, RuntimeGuardian
from nexus.projects import ProjectStore
from nexus.schema_objects import initialize_domain


POLICY = Policy(frozenset({"projects.read", "projects.propose", "projects.review",
                           "projects.run", "projects.control", "agents.read", "agents.run",
                           "guardian.stop", "guardian.resume"}))
TASK = {"key": "plan", "title": "Plan", "kind": "agent", "acceptance": "Verified",
        "arguments": {"role": "planner", "goal": "Synthetic review"}, "depends_on": []}


def _paths(root):
    data, security = root / "fixture.db", root / "security.db"
    data.touch()
    security.touch(mode=0o600)
    RuntimeGuardian(security, POLICY)
    return data, security


def _worker(data, security, channel):
    # Bootstrap before creating the active project. Only the supervisor in the
    # test may end this process, and only after the committed claim is visible.
    guardian = RuntimeGuardian(security, POLICY, shared_control=True)
    store = ProjectStore(data)
    agents = AgentTasks(data)
    project = store.create(guardian, "Fixture", [TASK], {"max_attempts": 1})["id"]
    store.transition(guardian, project, "approve", True)
    advisory = agents.advisory

    def hold(role, goal):
        result = advisory(role, goal)
        channel.send(project)
        if not channel.poll(20) or channel.recv() != "continue":
            raise RuntimeError("Fixture synchronization failed")
        return result

    with patch.object(agents, "advisory", side_effect=hold), patch(
            "nexus.resources.snapshot", return_value={"ram": {"available": 4 * 1024**3}}):
        try:
            store.run(guardian, None, project, "plan", True, lambda _: None, agents)
        except PermissionError:
            channel.send("denied")
        else:
            channel.send("published")


@pytest.mark.skipif(os.name != "posix", reason="Shared Guardian uses POSIX locks")
@pytest.mark.parametrize("scenario", ["crash", "revoke"])
def test_live_claim_has_one_owner_and_no_implicit_replay(tmp_path, scenario):
    data, security = _paths(tmp_path)
    guardian = RuntimeGuardian(security, POLICY, shared_control=True)
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    worker = ctx.Process(target=_worker, args=(data, security, child))
    worker.start()
    child.close()
    try:
        assert parent.poll(20)
        project = parent.recv()
        peer = ProjectStore(data)
        assert peer.get(guardian, project)["tasks"][0]["state"] == "running"
        with pytest.raises(ValueError, match="execution busy"):
            peer.run(guardian, None, project, "plan", True, lambda _: pytest.fail("Second admission"))
        if scenario == "crash":
            worker.kill()
        else:
            # Stop and resume entirely between the executor's two checks.
            guardian.set_stopped(True)
            assert RuntimeGuardian(security, POLICY, shared_control=True).status()["stopped"]
            guardian.set_stopped(False)
            parent.send("continue")
            assert parent.poll(20) and parent.recv() == "denied"
        worker.join(20)
        assert not worker.is_alive()
        if scenario == "crash":
            assert worker.exitcode < 0
        else:
            assert worker.exitcode == 0
    finally:
        parent.close()
        if worker.is_alive():
            worker.kill()
            worker.join(10)
        worker.close()

    for _ in range(2):
        reopened = ProjectStore(data)
        state = reopened.get(guardian, project)
        task, = state["tasks"]
        assert state["state"] == "paused"
        assert task["state"] == ("interrupted" if scenario == "crash" else "failed")
        assert task["result"] is None and state["attempts_used"] == 1
        assert not state["recovery"]["retry"]
        assert not state["coordination"]["suggested_batch"]
        row, = reopened.delegation_evidence(guardian, project)["formal"]
        assert row["receipt_sha256"] is None
        assert [e["action"] for e in row["events"]] == ["claimed", task["state"]]
    reopened.transition(guardian, project, "resume", True,
                        expected_checkpoint=state["recovery"]["resume"])
    assert reopened.get(guardian, project)["attempts_used"] == 1
    with pytest.raises(ValueError):
        reopened.reconcile(guardian, project, "plan", True, "0"*64)


def test_agenda_and_saved_review_cannot_dispatch_a_project(tmp_path):
    data, security = _paths(tmp_path)
    guardian = RuntimeGuardian(security, POLICY)
    store = ProjectStore(data)
    agents = AgentTasks(data)
    project = store.create(guardian, "Fixture", [TASK])["id"]
    store.transition(guardian, project, "approve", True)
    before = store.get(guardian, project)["coordination"]
    proposal = AutonomyPreview(objective="Fixture", budget_minutes=5,
                               steps=[{"kind": "verify", "minutes": 5}])
    approval = Approval(confirmed=True, expected_revision=0, proposal=proposal)
    assert append_revision(data, approval) == read_revision(data)
    with pytest.raises(ValueError):
        append_revision(data, approval)
    now = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)
    event = {"id": "fixture", "title": "Check", "date": "2026-12-30", "timezone": "UTC",
             "reminder": True, "notify": True, "projectId": project, "taskKey": "plan",
             "repeat": {"frequency": "daily", "count": 2}}
    with closing(store.connect()) as db, db:
        initialize_domain(db, "agenda")
        db.execute("INSERT INTO agenda_collection VALUES ('agenda',1,?,?)",
                   (json.dumps([event]), now.isoformat()))
        assert claim_due(db, now, allow_projects=False) == 0
        assert claim_due(db, now) == 1
    with closing(store.connect()) as db, db:
        assert claim_due(db, now) == 0
        assert claim_due(db, now + timedelta(days=1), lookback=1) == 1
    assert store.get(guardian, project)["coordination"] == before
    assert not agents.list()
    assert store.get(guardian, project)["attempts_used"] == 0
