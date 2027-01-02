"""Exercise concurrent delegation reports and external stop on disposable stores.

From apps/backend run PYTHONPATH=. python tests/test_delegation_contention.py
Only synthetic projects are used. The command accepts no database paths.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager, ExitStack
import json
from math import ceil
import multiprocessing
from pathlib import Path
from runpy import run_path
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic_ns, sleep
from unittest.mock import patch

import pytest

from nexus import project_evidence
from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_storage import open_guardian, provision_guardian
from nexus.projects import ProjectStore
from nexus.schema import check_schema


READ = Policy(frozenset({"projects.read", "agents.read"}))
CONTROL = Policy(frozenset({"guardian.stop", "guardian.resume"}))
CTX = multiprocessing.get_context("spawn")


def _fixture(root, rows):
    path = root / "projects.db"
    seed = run_path(str(Path(__file__).resolve().parents[2] / "desktop" /
                        "smoke_delegation_isolation.py"))["seed"]
    # Only project setup needs a reproducible memory sample. No inference.
    with patch("nexus.resources.effective_memory", return_value={"total": 4 << 30, "available": 4 << 30}):
        projects = seed(path)
    source, security = root / "source", root / "security"
    source.mkdir(mode=0o700)
    security.mkdir(mode=0o700)
    legacy = source / "fixture.db"
    legacy.touch(mode=0o600)
    RuntimeGuardian(legacy, CONTROL)
    control = provision_guardian(security, legacy, CONTROL, confirmed_quiesced=True)
    control.set_stopped(False)
    target = control.path
    del control
    with closing(sqlite3.connect(target)) as db, db:
        actions = ("projects.read", "agents.read")
        db.executemany("INSERT INTO guardian_audit(timestamp,action,decision) "
                       "VALUES ('2027-01-01T00:00:00.000000+00:00',?,'allow')",
                       ((actions[i % 2],) for i in range(rows)))
    reader = open_guardian(security, READ)
    store = ProjectStore(path)
    reports = [(key, store.delegation_evidence(reader, key)) for key in projects]
    receipts = {item["receipt_sha256"] for _, report in reports
                for item in report["formal"] + report["advisory"]}
    assert len(receipts) == 6 and None not in receipts
    return path, security, reports


def _recv(pipe):
    assert pipe.poll(45), "Timed out waiting for a fixture process"
    return pipe.recv()


def _stream(store, reader, key, reference, pipe):
    read = store.delegation_evidence
    assert _recv(pipe) == "warmup"
    assert read(reader, key) == reference
    pipe.send("ready")
    assert _recv(pipe) == "start"
    samples = []
    deadline = monotonic_ns() + 45_000_000_000
    while not pipe.poll():
        start = monotonic_ns()
        assert start < deadline, "Missing stop signal"
        try:
            result = read(reader, key)
        except PermissionError:
            samples.append((start, monotonic_ns(), False))
        else:
            samples.append((start, monotonic_ns(), True))
            assert result == reference
    assert pipe.recv() == "stopped"
    # Explicit probe starts strictly after set_stopped(True) has returned.
    with pytest.raises(PermissionError, match="^projects[.]read$"):
        read(reader, key)
    pipe.send((monotonic_ns(), samples))
    assert _recv(pipe) == "resumed"
    assert read(reader, key) == reference
    pipe.send("recovered")


def _service(path, security, jobs):
    store = ProjectStore(path)
    reader = open_guardian(security, READ)
    jobs[0][2].send("initialized")
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [pool.submit(_stream, store, reader, *job) for job in jobs]
        for future in futures:
            future.result(timeout=90)


def _held(path, security, jobs):
    # Hold an actual SQLite reader, before returning the captured inputs.
    (key, reference, pipe), = jobs
    reader = open_guardian(security, READ)
    store = ProjectStore(path)
    original = project_evidence.capture

    def hold(db, state):
        snapshot = original(db, state)
        assert db.in_transaction and state["id"] == key
        pipe.send("ready")
        assert _recv(pipe) == "resumed"
        return snapshot

    with patch.object(project_evidence, "capture", hold):
        with pytest.raises(PermissionError, match="Publication revoked"):
            store.delegation_evidence(reader, key)
    assert store.delegation_evidence(reader, key) == reference
    pipe.send("recovered")


@contextmanager
def _process(target, path, security, reports):
    with ExitStack() as stack:
        jobs, parents = [], []
        for key, reference in reports:
            parent, child = CTX.Pipe()
            stack.callback(parent.close)
            stack.callback(child.close)
            jobs.append((key, reference, child))
            parents.append(parent)
        proc = CTX.Process(target=target, args=(path, security, jobs))
        proc.start()
        try:
            for _, _, child in jobs:
                child.close()
            yield parents
            proc.join(15)
            assert proc.exitcode == 0
        finally:
            if proc.is_alive():
                proc.kill()
            proc.join(15)
            proc.close()


def _exercise(path, security, reports, groups, seconds):
    control = open_guardian(security, CONTROL)
    initial = control.stop_generation()
    with ExitStack() as stack:
        # ProjectStore startup may perform recovery writes. Finish it in each
        # service before holding a project read transaction open.
        streams = []
        for group in groups:
            pipes = stack.enter_context(_process(_service, path, security, group))
            assert _recv(pipes[0]) == "initialized"
            streams.extend(pipes)
        held, = stack.enter_context(_process(_held, path, security, reports[:1]))
        assert _recv(held) == "ready"
        # Keep the first reader from saturating the audit store while a
        # second process is still setting up. Only the timed load overlaps.
        for pipe in streams:
            pipe.send("warmup")
            assert _recv(pipe) == "ready"
        start = monotonic_ns()
        for pipe in streams:
            pipe.send("start")
        sleep(seconds)
        requested = monotonic_ns()
        control.set_stopped(True)
        stopped = monotonic_ns()
        for pipe in streams:
            pipe.send("stopped")
        probes = [_recv(pipe) for pipe in streams]
        generation = control.stop_generation()
        assert generation > initial and control.status()["stopped"]
        control.set_stopped(False)
        assert control.stop_generation() > generation and not control.status()["stopped"]
        for pipe in [held, *streams]:
            pipe.send("resumed")
        for pipe in [held, *streams]:
            assert _recv(pipe) == "recovered"

    # Overlapping calls may linearize before the stop. Never infer publication
    # order from return time alone. Keep their counts separate from steady load.
    samples = [s for _, batch in probes for s in batch]
    assert all(begin < stopped for begin, _, ok in samples if ok), "New read accepted after stop"
    assert all(end >= requested for _, end, ok in samples if not ok)
    elapsed = sorted((end - begin) / 1e6 for begin, end, ok in samples
                     if ok and begin >= start and end < requested)
    per_reader = [sum(ok and begin >= start and end < requested for begin, end, ok in batch)
                  for _, batch in probes]
    ack = max(end for end, _ in probes)
    with closing(sqlite3.connect(control.path)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("SELECT action,decision FROM guardian_audit WHERE id=?",
                          (generation,)).fetchone() == ("guardian.stop", "allow")
        denied, = db.execute("SELECT COUNT(*) FROM guardian_audit WHERE id>? AND "
                             "action='projects.read' AND decision='deny'", (generation,)).fetchone()
        assert denied >= len(streams)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    check_schema(path)
    return dict(reads=len(elapsed), per_reader=per_reader, per_second=len(elapsed) * 1e9 / (requested - start),
                median_ms=median(elapsed) if elapsed else None,
                p95_ms=elapsed[ceil(len(elapsed) * .95) - 1] if elapsed else None,
                stop_ms=(stopped - requested) / 1e6, all_denied_ms=(ack - requested) / 1e6,
                overlapping_success=sum(ok and end >= requested for _, end, ok in samples),
                returned_after_stop=sum(ok and end >= stopped for _, end, ok in samples),
                denied_probes=len(streams), stale_rejected=1, recovered=len(streams) + 1)


def _run(mode, rows, seconds):
    with TemporaryDirectory() as tmp:
        path, security, reports = _fixture(Path(tmp).resolve(), rows)
        groups = {"single": [reports[:1]], "shared": [reports],
                  "independent": [[report] for report in reports]}[mode]
        return dict(mode=mode, rows=rows, seconds=seconds,
                    **_exercise(path, security, reports, groups, seconds))


@pytest.mark.parametrize("mode", ["shared", "independent"])
def test_concurrent_revocation_and_receipt_recovery(mode):
    result = _run(mode, 7204, .1)
    assert result["denied_probes"] == 2
    assert result["recovered"] == 3 and result["stale_rejected"] == 1


def _snapshot(path):
    tables = ("strategic_projects", "strategic_tasks", "strategic_events", "strategic_control",
              "strategic_metadata", "agent_tasks", "agent_execution_events", "agent_dot_bindings")
    with closing(sqlite3.connect(path)) as db:
        db.execute("BEGIN")
        return {table: db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
                for table in tables}


def test_busy_guardian_blocks_publication_until_a_fresh_read(tmp_path):
    path, security, reports = _fixture(tmp_path.resolve(), 0)
    reader = open_guardian(security, READ)
    store = ProjectStore(path)
    key, reference = reports[0]
    original = project_evidence.evidence
    before = _snapshot(path)
    epoch = reader.epoch
    with closing(sqlite3.connect(reader.path)) as blocker:
        def block_after_read(*args):
            report = original(*args)
            assert report == reference
            blocker.execute("BEGIN EXCLUSIVE")
            return report

        with patch.object(project_evidence, "evidence", block_after_read):
            with pytest.raises(PermissionError, match="Publication revoked"):
                store.delegation_evidence(reader, key)
        with pytest.raises(PermissionError, match="Shared Guardian state unavailable"):
            reader.stop_generation()
    assert reader.epoch > epoch
    assert store.delegation_evidence(reader, key) == reference
    assert _snapshot(path) == before


@pytest.mark.parametrize("mode", ["delete", "wal"])
def test_idle_startup_during_held_delegation_read(tmp_path, mode):
    path, security, reports = _fixture(tmp_path.resolve(), 0)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute(f"PRAGMA journal_mode={mode}").fetchone() == (mode,)
    control = open_guardian(security, CONTROL)
    reader = open_guardian(security, READ)
    before = _snapshot(path)
    with _process(_held, path, security, reports[:1]) as (pipe,):
        assert _recv(pipe) == "ready"
        for _ in range(2):
            peer = ProjectStore(path)
            for key, reference in reports:
                assert peer.delegation_evidence(reader, key) == reference
        control.set_stopped(True)
        control.set_stopped(False)
        pipe.send("resumed")
        assert _recv(pipe) == "recovered"
    assert _snapshot(path) == before
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == (mode,)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    check_schema(path)


@pytest.mark.parametrize("scenario", ["active", "abandoned", "paused_with_claim"])
def test_required_recovery_is_atomic_and_never_replays(tmp_path, scenario):
    path, security, reports = _fixture(tmp_path.resolve(), 0)
    store = ProjectStore(path)
    author = open_guardian(security, Policy(frozenset({"projects.propose", "projects.review", "agents.run"})))
    task = dict(key="plan", title="Plan", acceptance="Review", kind="agent",
                arguments=dict(role="planner", goal="Synthetic"), depends_on=[])
    key = store.create(author, "Startup", [task])["id"]
    store.transition(author, key, "approve", True)
    claimed = scenario != "active"
    with closing(sqlite3.connect(path)) as db, db:
        assert db.execute("PRAGMA journal_mode=DELETE").fetchone() == ("delete",)
        if claimed:
            db.execute("UPDATE strategic_tasks SET state='running', attempts=1, claim='orphan' "
                       "WHERE project_id=?", (key,))
            store.event(db, key, "plan", "claimed")
        if scenario == "paused_with_claim":
            db.execute("UPDATE strategic_projects SET state='paused' WHERE id=?", (key,))

    # A real write still needs exclusive access to commit. A failed attempt
    # must leave no partial event or task change behind.
    before = _snapshot(path)
    with closing(sqlite3.connect(path)) as blocker:
        blocker.execute("BEGIN")
        blocker.execute("SELECT * FROM strategic_tasks").fetchall()
        with pytest.raises(sqlite3.OperationalError) as error:
            ProjectStore(path)
        assert error.value.sqlite_errorcode == sqlite3.SQLITE_BUSY
        assert _snapshot(path) == before

    reader = open_guardian(security, READ)
    recovered = None
    for _ in range(2):
        reopened = ProjectStore(path)
        state = reopened.get(reader, key)
        item, = state["tasks"]
        assert state["state"] == "paused" and state["attempts_used"] == int(claimed)
        assert item["state"] == ("interrupted" if claimed else "pending")
        assert item["result"] is None and not item["ready"]
        events = reopened.audit(reader, key)
        assert sum(event["action"] == "interrupted" for event in events) == int(claimed)
        assert sum(event["action"] == "claimed" for event in events) == int(claimed)
        formal, = reopened.delegation_evidence(reader, key)["formal"]
        assert formal["receipt_sha256"] is None
        for project, reference in reports:
            assert reopened.delegation_evidence(reader, project) == reference
        after = _snapshot(path)
        if recovered is not None:
            assert after == recovered
        recovered = after
        for table in ("agent_tasks", "agent_execution_events", "agent_dot_bindings"):
            assert after[table] == before[table]
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT claim FROM strategic_tasks WHERE project_id=?", (key,)).fetchone() == (None,)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


def _backend_fixture(tmp_path, monkeypatch, managed):
    """Synthetic layout for the real ASGI lifespan, without launching a release."""
    root = tmp_path.resolve()
    path, security, reports = _fixture(root, 0)
    data = root / "local"
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    monkeypatch.delenv("NEXUS_MANAGED_RELEASE", raising=False)
    monkeypatch.delenv("NEXUS_GUARDIAN_ROOT", raising=False)
    if managed:
        sha = "b" * 40
        layout = root / "managed"
        data = layout / "state" / sha
        release = layout / "releases" / sha
        for folder in (layout, data.parent, data, release.parent, release):
            folder.mkdir(mode=0o700)
        (layout / "current").symlink_to("releases/" + sha)
        marker = release / "approved-release"
        marker.touch(mode=0o600)
        marker.write_text(sha + "\n")
        monkeypatch.setenv("NEXUS_MANAGED_RELEASE", sha)
        monkeypatch.setenv("NEXUS_GUARDIAN_ROOT", str(security))
    else:
        data.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    (data / "nexus").mkdir(mode=0o700)
    directory = data / "nexus" / "foundation"
    directory.mkdir(mode=0o700)
    return path.rename(directory / "nexus.db"), security, reports


@pytest.mark.parametrize("managed", [False, True])
@pytest.mark.parametrize("mode", ["delete", "wal"])
def test_backend_startup_during_delegation_audit(tmp_path, monkeypatch, managed, mode):
    from fastapi.testclient import TestClient
    from nexus.main import app

    path, security, reports = _backend_fixture(tmp_path, monkeypatch, managed)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute(f"PRAGMA journal_mode={mode}").fetchone() == (mode,)
    control = open_guardian(security, CONTROL)
    # First boot performs any required changes before testing an idle restart.
    with TestClient(app, base_url="http://127.0.0.1"):
        assert app.state.db == path
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (int(managed),)
    before = _snapshot(path)
    with ExitStack() as stack:
        pipes = []
        for report in reports:
            pipe, = stack.enter_context(_process(_held, path, security, [report]))
            assert _recv(pipe) == "ready"
            pipes.append(pipe)
        with TestClient(app, base_url="http://127.0.0.1") as client:
            assert app.state.core.guardian.shared_control is managed
            assert client.get("/health").status_code == 401
            client.headers["Authorization"] = "Bearer " + app.state.token
            if managed or mode == "wal":
                assert client.get("/health").status_code == 200
                for key, reference in reports:
                    assert client.get(f"/api/v1/projects/{key}/delegations").json() == reference
            control.set_stopped(True)
            if managed:
                # Managed access is audited in the separate security store.
                assert client.get(f"/api/v1/projects/{reports[0][0]}/delegations").status_code == 403
            control.set_stopped(False)
            for pipe in pipes:
                pipe.send("resumed")
                assert _recv(pipe) == "recovered"
            # In DELETE mode embedded access auditing must wait for release.
            assert client.get("/health").json()["database"] == "ok"
            for key, reference in reports:
                response = client.get(f"/api/v1/projects/{key}/delegations")
                assert response.status_code == 200 and response.json() == reference
    assert _snapshot(path) == before
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == (mode,)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    check_schema(path)


def test_backend_cannot_skip_required_embedded_stop(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app

    path, security, _ = _backend_fixture(tmp_path, monkeypatch, True)
    with closing(sqlite3.connect(path)) as reader:
        assert reader.execute("PRAGMA journal_mode=DELETE").fetchone() == ("delete",)
        reader.execute("BEGIN")
        assert reader.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (0,)
        with pytest.raises(sqlite3.OperationalError) as error:
            with TestClient(app, base_url="http://127.0.0.1"):
                pytest.fail("Backend ready without the required embedded stop")
        assert error.value.sqlite_errorcode == sqlite3.SQLITE_BUSY
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (0,)
    # The first attempt must release its backend lease for a clean restart.
    with TestClient(app, base_url="http://127.0.0.1"):
        assert app.state.core.guardian.shared_control
        assert not open_guardian(security, CONTROL).status()["stopped"]
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (1,)


def test_backend_startup_commits_required_work_once(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.agents import AgentTasks
    from nexus.main import app

    path, _, _ = _backend_fixture(tmp_path, monkeypatch, True)
    with closing(AgentTasks(path)) as queue:
        task = queue.submit("planner", "Synthetic")["id"]
        assert queue.transition(task, "queued", "running")
    with closing(sqlite3.connect(path)) as db, db:
        db.executemany("INSERT INTO daily_journals VALUES (?,?,?,?,?,?)", [
            ("2001-01-01", "UTC", "old", "{}", "2001-01-01", "2001-01-31"),
            ("2099-01-01", "UTC", "new", "{}", "2099-01-01", "2099-01-31"),
        ])
    for _ in range(2):
        with TestClient(app, base_url="http://127.0.0.1"):
            assert app.state.agents.get(task)["state"] == "interrupted"
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (1,)
            assert db.execute("SELECT entry_id FROM daily_journals").fetchall() == [("new",)]
            events = db.execute("SELECT state FROM agent_execution_events WHERE task_id=? ORDER BY id",
                                (task,)).fetchall()
            assert events == [("queued",), ("running",), ("interrupted",)]


def test_full_project_event_window_preserves_receipts_and_order(tmp_path):
    path, security, reports = _fixture(tmp_path.resolve(), 0)
    reader = open_guardian(security, READ)
    store = ProjectStore(path)
    (key, reference), (other, unchanged) = reports
    with closing(store.connect()) as db, db:
        count = db.execute("SELECT count(*) FROM strategic_events").fetchone()[0]
        db.executemany("""INSERT INTO strategic_events(project_id,task_key,action,timestamp)
                          VALUES(?,?,?,datetime('now'))""",
                       ((key, None, "paused") if i % 2 else (key, "plan", "unrelated")
                        for i in range(2000 - count)))
    assert store.delegation_evidence(reader, key) == reference
    actions = ["claimed", "failed", "retry_authorized", "interrupted",
               "agent_handoff", "result_ready", "accepted"]
    with closing(store.connect()) as db, db:
        for action in actions:
            store.event(db, key, "review", action)
        assert db.execute("SELECT count(*) FROM strategic_events").fetchone()[0] == 2000
    rows = store.delegation_evidence(reader, key)["formal"]
    review = next(row for row in rows if row["task_key"] == "review")
    prior = next(row for row in reference["formal"] if row["task_key"] == "review")
    assert review["receipt_sha256"] == prior["receipt_sha256"]
    assert [event["action"] for event in review["events"][-len(actions):]] == actions
    assert store.delegation_evidence(reader, other) == unchanged


def _publishing(path, security, jobs):
    """Pause at the final authorization boundary, after reading the project."""
    (key, reference, pipe), = jobs
    reader = open_guardian(security, READ)
    store = ProjectStore(path)
    publish = reader.authorized_publication

    @contextmanager
    def wait_for_revocation(epoch, actions):
        pipe.send("ready")
        assert _recv(pipe) == "resumed"
        with publish(epoch, actions):
            yield

    with patch.object(reader, "authorized_publication", wait_for_revocation):
        with pytest.raises(PermissionError, match="Publication revoked"):
            store.delegation_evidence(reader, key)
    assert store.delegation_evidence(reader, key) == reference
    pipe.send("recovered")


def _validating(path, security, jobs):
    """Pause outside SQLite, during verification and before final authorization."""
    (key, reference, pipe), = jobs
    reader = open_guardian(security, READ)
    store = ProjectStore(path)
    verify = project_evidence.advisory

    def wait_during_validation(*args):
        pipe.send("ready")
        assert _recv(pipe) == "resumed"
        return verify(*args)

    with patch.object(project_evidence, "advisory", wait_during_validation):
        with pytest.raises(PermissionError, match="Publication revoked"):
            store.delegation_evidence(reader, key)
    assert store.delegation_evidence(reader, key) == reference
    pipe.send("recovered")


@pytest.mark.parametrize("worker", [_validating, _publishing])
def test_two_pending_publications_allow_embedded_access_logging(tmp_path, monkeypatch, worker):
    from fastapi.testclient import TestClient
    from nexus.main import app

    path, security, reports = _backend_fixture(tmp_path, monkeypatch, False)
    control = open_guardian(security, CONTROL)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA journal_mode=DELETE").fetchone() == ("delete",)
    with TestClient(app, base_url="http://127.0.0.1") as client, ExitStack() as stack:
        assert app.state.db == path and not app.state.core.guardian.shared_control
        before = _snapshot(path)
        pipes = []
        for report in reports:
            pipe, = stack.enter_context(_process(worker, path, security, [report]))
            assert _recv(pipe) == "ready"
            pipes.append(pipe)
        with closing(sqlite3.connect(path, timeout=0)) as db:
            # A pending publication must not retain a project read lock.
            db.execute("BEGIN EXCLUSIVE")
            last = db.execute("SELECT max(id) FROM guardian_audit").fetchone()[0] or 0
            db.rollback()
        assert client.get("/health").status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get("/health").status_code == 200
        for key, reference in reports:
            response = client.get(f"/api/v1/projects/{key}/delegations")
            assert response.status_code == 200 and response.json() == reference
        with closing(sqlite3.connect(path)) as db:
            allowed = db.execute("SELECT action FROM guardian_audit WHERE id>? "
                                 "AND action IN ('projects.read','agents.read') "
                                 "AND decision='allow' ORDER BY id", (last,)).fetchall()
            assert allowed == [("projects.read",), ("agents.read",)] * 2
        control.set_stopped(True)
        control.set_stopped(False)
        for pipe in pipes:
            pipe.send("resumed")
            assert _recv(pipe) == "recovered"
        assert _snapshot(path) == before


@pytest.mark.parametrize("mode", ["delete", "wal"])
def test_pending_publication_never_mixes_project_revisions(tmp_path, mode):
    path, security, reports = _fixture(tmp_path.resolve(), 0)
    reader = open_guardian(security, READ)
    store = ProjectStore(path)
    key, reference = reports[0]
    publish = reader.authorized_publication
    task = reference["advisory"][0]["execution_id"]
    with closing(sqlite3.connect(path, timeout=0)) as writer:
        assert writer.execute(f"PRAGMA journal_mode={mode}").fetchone() == (mode,)

        @contextmanager
        def change_after_read(epoch, actions):
            with writer:
                writer.execute("UPDATE strategic_control SET revision=revision+1 WHERE project_id=?", (key,))
                writer.execute("DELETE FROM agent_execution_events WHERE task_id=? AND state='queued'", (task,))
            with publish(epoch, actions):
                yield

        with patch.object(reader, "authorized_publication", change_after_read):
            assert store.delegation_evidence(reader, key) == reference
        fresh = store.delegation_evidence(reader, key)
        assert fresh["checkpoint"] != reference["checkpoint"]
        assert fresh["formal"] == reference["formal"]
        assert fresh["advisory"][0]["receipt_sha256"] is None
        assert not fresh["advisory"][0]["trace_complete"]
        assert writer.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not writer.execute("PRAGMA foreign_key_check").fetchall()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    for rows in (0, 100000):
        for mode in ("single", "shared", "independent"):
            print(json.dumps(_run(mode, rows, 10)), flush=True)
