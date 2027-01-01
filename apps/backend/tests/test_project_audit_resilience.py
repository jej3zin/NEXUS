"""R18. Real process boundaries and temporary databases, synthetic Dots only."""
from contextlib import closing, contextmanager
from hashlib import sha256
import json
import multiprocessing
import os
import signal
import sqlite3
from unittest.mock import patch
from uuid import uuid4

import pytest

from nexus import project_evidence
from nexus.agent_budget import BudgetConflict
from nexus.agent_usage import measure
from nexus.agents import AgentTasks
from nexus.dot_dispatch import binding_for
from nexus.guardian import Policy, RuntimeGuardian
from nexus.project_dot_budget import begin_dispatch, settle
from nexus.projects import ProjectStore
from nexus.schema import check_schema, initialize_schema


pytestmark = pytest.mark.skipif(os.name != "posix", reason="Shared Guardian and process locks")
POLICY = Policy(frozenset({"projects.read", "projects.propose", "projects.review", "projects.run",
                           "projects.control", "agents.read", "agents.run", "guardian.stop", "guardian.resume"}))
RESULT = "Private synthetic result"
TOKENS = 4608
TIME_US = 120_000_000


@pytest.fixture(params=["delete", "wal"])
def data(tmp_path, request):
    path = tmp_path / "fixture.db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute(f"PRAGMA journal_mode={request.param}").fetchone()[0] == request.param
    yield path
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    check_schema(path)


def _project(path, tokens=10 * TOKENS):
    security = path.with_name("security.db")
    security.touch(mode=0o600)
    RuntimeGuardian(security, POLICY)
    g = RuntimeGuardian(security, POLICY, shared_control=True)
    projects = ProjectStore(path)
    task = dict(key="review", title="Review", acceptance="Checked", depends_on=[], kind="agent",
                arguments=dict(role="reviewer", goal="Private synthetic review"))
    plan = dict(max_attempts=60, dot_tokens=tokens, dot_time_seconds=1200)
    project = projects.create(g, "Synthetic project", [task], plan)["id"]
    projects.transition(g, project, "approve", True)
    proposal = projects.get(g, project)["coordination"]["tasks"][0]["dot_handoff"]
    goal = proposal["goal"]
    receipt = dict(agent="reviewer", provider="ollama", model="local:test@" + "a" * 64,
                   skill=None, goal_sha256=sha256(goal.encode()).hexdigest(),
                   agent_revision=0, model_revision=1, guardian_epoch=g.epoch)
    binding = binding_for(g, receipt, uuid4().hex, project_ref=proposal["project_ref"])

    def read(reopen=False):
        store = ProjectStore(path) if reopen else projects
        report = store.delegation_evidence(g, project)
        assert report["authorization_to_execute"] is False
        assert report["invalid_bindings"] == 0
        assert report["specialist_audit"]["issue"] is None
        assert "Private synthetic" not in json.dumps(report)
        return report

    return read, goal, binding


@contextmanager
def _worker(target, *args, crash=False):
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    process = ctx.Process(target=target, args=(*args, child))
    process.start()
    child.close()
    try:
        yield parent
        if crash:
            process.kill()
        process.join(20)
        assert process.exitcode == (-signal.SIGKILL if crash else 0)
    finally:
        if process.is_alive():
            process.kill()
        process.join(20)
        parent.close()


def _receive(pipe):
    assert pipe.poll(20), "Fixture synchronization timed out"
    return pipe.recv()


def _sample(store, task, output=2):
    with patch("nexus.agent_usage.monotonic_ns", side_effect=[0, 2_000_000]):
        with measure(store, task, 512) as observe:
            observe(20, output)


def _start(store, goal, binding, phase):
    task = store.submit_dot("reviewer", goal, binding)["id"]
    if phase == "queued":
        return task
    review = binding["review_id"]
    assert store.transition(task, "queued", "running", dot_review=review)
    if phase == "running":
        return task
    begin_dispatch(store, task, binding)
    assert phase in {"started", "measured", "partial", "completed"}
    if phase != "started":
        _sample(store, task, None if phase == "partial" else 2)
    if phase == "completed":
        assert store.transition(task, "running", "completed", RESULT, dot_review=review)
    return task


def _receipt(task, binding):
    payload = ["dot-v1", task, binding, "completed", RESULT]
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _assert_budget(report, admissions, tokens, wall):
    assert report["advisory_budget"] == dict(used=admissions, limit=60, remaining=60 - admissions)
    for key, used in (("tokens", tokens), ("wall_us", wall)):
        balance = report["dot_budget"][key]
        assert (balance["used"], balance["remaining"]) == (used, balance["limit"] - used)


def _crash_writer(path, goal, binding, pipe):
    store = AgentTasks(path)
    tasks = {"completed": _start(store, goal, binding, "completed")}
    for phase in ("queued", "running", "started", "measured", "partial"):
        tasks[phase] = _start(store, goal, dict(binding, review_id=uuid4().hex), phase)
    pipe.send(tasks)
    assert _receive(pipe) == "write"

    def before_commit(db, *args):
        settle(db, *args)
        assert db.in_transaction
        assert db.execute("SELECT status FROM project_dot_reservations WHERE task_id=?",
                          (tasks["started"],)).fetchone()[0] == "measured"
        pipe.send("uncommitted")
        _receive(pipe)  # The supervisor kills only this process here.

    with patch("nexus.project_dot_budget.settle", before_commit):
        _sample(store, tasks["started"])
    raise AssertionError("Unexpected commit")


def test_crash_during_settlement_and_idempotent_recovery(data):
    read, goal, binding = _project(data)
    with closing(AgentTasks(data)) as peer:
        with _worker(_crash_writer, data, goal, binding, crash=True) as pipe:
            tasks = _receive(pipe)
            assert peer.recover_abandoned() == 0
            before = read()
            _assert_budget(before, 6, 4 * TOKENS + 44, 3 * TIME_US + 6000)
            pipe.send("write")
            assert _receive(pipe) == "uncommitted"
            assert read() == before
        assert peer.recover_abandoned() == 5
        assert peer.recover_abandoned() == 0
        assert not peer.activity()
    with closing(AgentTasks(data)) as restarted:
        assert restarted.recover_abandoned() == 0
    expected = _receipt(tasks["completed"], binding)
    completed, = [d for d in before["advisory"] if d["state"] == "completed"]
    assert completed["receipt_sha256"] == expected
    for report in (read(), read(reopen=True)):
        dots = {dot["execution_id"]: dot for dot in report["advisory"]}
        assert set(dots) == set(tasks.values())
        assert dots[tasks["completed"]]["receipt_sha256"] == expected
        _assert_budget(report, 6, 2 * TOKENS + 44, TIME_US + 6000)
        group, = report["specialist_audit"]["groups"]
        assert (group["interrupted"], group["released"], group["retained"]) == (5, 2, 1)
        assert (group["measured"], group["partial"], group["tokens"]) == (2, 1, 44)
        assert dots[tasks["started"]]["reservation_retained"] == "started"
        for phase in ("queued", "running"):
            assert dots[tasks[phase]]["reservation_release"]["reason"] == "interrupted"
        for phase, task in tasks.items():
            if phase != "completed":
                dot = dots[task]
                assert dot["state"] == "interrupted" and dot["receipt_sha256"] is None
                assert [e["state"] for e in dot["events"]].count("interrupted") == 1


def _compete(path, goal, binding, pipe):
    with closing(AgentTasks(path)) as store:
        pipe.send("ready")
        assert _receive(pipe) == "go"
        try:
            task = _start(store, goal, binding, "queued")
        except BudgetConflict as error:
            pipe.send(error.reason)
            return
        pipe.send(task)
        assert _receive(pipe) == "cancel"
        assert store.cancel(task)
        pipe.send("cancelled")


def test_last_reservation_has_one_owner(data):
    read, goal, binding = _project(data, tokens=TOKENS)
    other = dict(binding, review_id=uuid4().hex)
    with _worker(_compete, data, goal, binding) as a, _worker(_compete, data, goal, other) as b:
        assert _receive(a) == _receive(b) == "ready"
        a.send("go")
        b.send("go")
        results = [_receive(a), _receive(b)]
        assert results.count("dot_tokens") == 1
        winner = 1 - results.index("dot_tokens")
        report = read()
        _assert_budget(report, 1, TOKENS, TIME_US)
        dot, = report["advisory"]
        assert dot["execution_id"] == results[winner] and dot["state"] == "queued"
        pipe = (a, b)[winner]
        pipe.send("cancel")
        assert _receive(pipe) == "cancelled"
    _assert_budget(read(), 1, 0, 0)
    with closing(AgentTasks(data)) as store:
        _start(store, goal, dict(binding, review_id=uuid4().hex), "completed")
    _assert_budget(read(reopen=True), 2, 22, 2000)


def _grow(path, goal, binding, pipe):
    # Bulk-load unrelated fixture rows. The actual SQLite triggers prune events.
    # The last usage row goes through measure() so its real retention runs too.
    binding.pop("project_ref")
    with closing(AgentTasks(path)) as store, closing(store.connect()) as db:
        while count := _receive(pipe):
            rows = []
            for _ in range(count):
                task, review = str(uuid4()), uuid4().hex
                intent = json.dumps(dict(binding, review_id=review), sort_keys=True, separators=(",", ":"))
                rows.append((task, review, intent))
            with db:
                # Synchronize after one write. Waiting after a large batch can
                # deadlock the fixture when DELETE spills and needs EXCLUSIVE.
                insert = """INSERT INTO agent_tasks VALUES
                            (?,'reviewer',?,'completed',?,datetime('now'))"""
                db.execute(insert, (rows[0][0], goal, RESULT))
                db.execute("INSERT INTO agent_dot_bindings VALUES (?,?,?)", rows[0])
                pipe.send("uncommitted")
                assert _receive(pipe) == "commit"
                db.executemany(insert, [(task, goal, RESULT) for task, _, _ in rows[1:]])
                db.executemany("INSERT INTO agent_dot_bindings VALUES (?,?,?)", rows[1:])
                db.executemany("""INSERT INTO agent_inference_usage
                                  (task_id,wall_us,input_tokens,output_tokens) VALUES (?,2000,20,2)""",
                               [(task,) for task, _, _ in rows[:-1]])
            _sample(store, rows[-1][0])
            pipe.send("committed")


def test_growth_across_event_binding_and_usage_windows(data):
    read, goal, binding = _project(data)
    with closing(AgentTasks(data)) as store:
        task = _start(store, goal, binding, "completed")
    expected = _receipt(task, binding)
    last = read()
    assert last["advisory"][0]["receipt_sha256"] == expected
    # Exercise every boundary, then keep accumulating history for longer local runs.
    batches = int(os.environ.get("NEXUS_AUDIT_STRESS_ROUNDS", "2"))
    assert 1 <= batches <= 1000
    sizes = [200] * 9 + [197, 1, 1, 1] + [200] * batches
    total = 0
    with _worker(_grow, data, goal, binding) as pipe:
        for size in sizes:
            pipe.send(size)
            assert _receive(pipe) == "uncommitted"
            assert read() == last
            pipe.send("commit")
            assert _receive(pipe) == "committed"
            total += size
            last = read()
            _assert_budget(last, 1, 22, 2000)
            group, = last["specialist_audit"]["groups"]
            assert (group["completed"], group["measured"], group["tokens"]) == (1, 1, 22)
            assert group["trace_gaps"] == int(total > 1997)
            assert last["window_limited"] == (total >= 2000)
            if total >= 2000:
                assert last["advisory"] == []
            else:
                dot, = last["advisory"]
                assert dot["execution_id"] == task
                assert len(dot["events"]) == min(3, 2000 - total)
                assert dot["trace_complete"] == (total <= 1997)
                assert dot["receipt_sha256"] == (expected if total <= 1997 else None)
        pipe.send(0)
    with closing(sqlite3.connect(data)) as db:
        assert db.execute("SELECT count(*) FROM agent_dot_bindings").fetchone()[0] == total + 1
        for table in ("agent_inference_usage", "agent_execution_events"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 2000
            assert not db.execute(f"SELECT 1 FROM {table} WHERE task_id=?", (task,)).fetchone()
    new = dict(binding, review_id=uuid4().hex)
    with closing(AgentTasks(data)) as store:
        fresh = _start(store, goal, new, "completed")
    report = read(reopen=True)
    _assert_budget(report, 2, 44, 4000)
    dot, = report["advisory"]
    assert dot["receipt_sha256"] == _receipt(fresh, new)
    group, = report["specialist_audit"]["groups"]
    assert (group["completed"], group["trace_gaps"], group["measured"]) == (2, 1, 2)


def _revoke(security, pipe):
    controller = RuntimeGuardian(security, POLICY, shared_control=True)
    pipe.send("ready")
    assert _receive(pipe) == "revoke"
    controller.set_stopped(True)
    controller.set_stopped(False)
    pipe.send("resumed")


def test_revocation_after_read_prevents_stale_publication(data):
    read, goal, binding = _project(data)
    with closing(AgentTasks(data)) as store:
        _start(store, goal, binding, "completed")
    before = read()
    evidence = project_evidence.evidence
    with _worker(_revoke, data.with_name("security.db")) as pipe:
        assert _receive(pipe) == "ready"

        def revoke_after_snapshot(db, state):
            report = evidence(db, state)
            pipe.send("revoke")
            assert _receive(pipe) == "resumed"
            return report

        with patch.object(project_evidence, "evidence", revoke_after_snapshot):
            with pytest.raises(PermissionError, match="Publication revoked"):
                read()
    assert read() == before


def _exclusive_writer(path, pipe):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA cache_size=5")
        db.execute("BEGIN EXCLUSIVE")
        db.execute("UPDATE project_dot_reservations SET tokens=1")
        db.execute("UPDATE agent_tasks SET result='Uncommitted'")
        # Force dirty pages out of the small writer cache before the kill.
        db.execute("CREATE TABLE transient_payload AS SELECT zeroblob(262144) AS data")
        pipe.send("exclusive")
        _receive(pipe)


def test_exclusive_writer_crash_never_publishes_partial_changes(data):
    read, goal, binding = _project(data)
    with closing(AgentTasks(data)) as store:
        _start(store, goal, binding, "completed")
    before = read()
    with closing(sqlite3.connect(data)) as db:
        mode = db.execute("PRAGMA journal_mode").fetchone()[0]
    with _worker(_exclusive_writer, data, crash=True) as pipe:
        assert _receive(pipe) == "exclusive"
        if mode == "delete":
            with pytest.raises(sqlite3.OperationalError) as unavailable:
                read()
            assert unavailable.value.sqlite_errorcode == sqlite3.SQLITE_BUSY
        else:
            assert read() == before
    # Same writable schema initialization as backend startup, before read-only checks.
    initialize_schema(data)
    check_schema(data)
    with closing(sqlite3.connect(data)) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='transient_payload'").fetchone()
    assert read() == before
