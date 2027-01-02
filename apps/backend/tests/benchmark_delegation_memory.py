"""Synthetic read pressure. From apps/backend run
PYTHONPATH=. python tests/benchmark_delegation_memory.py

Only disposable stores. All output is aggregate. Allocation tracking, timing
and forced contention run separately so tracing cannot inflate writer delays.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import gc
import json
import sqlite3
from statistics import median
from threading import Event
from time import monotonic_ns
import tracemalloc
from unittest.mock import patch
from uuid import uuid4

from nexus import project_evidence
from nexus.agent_usage import measure
from test_project_dot import ProjectDotTests


def _populate(case, mode, scenario):
    case.start_project(max_attempts=60, dot_tokens=60*4608, dot_time_seconds=1200)
    with closing(case.projects.connect()) as db:
        assert db.execute("PRAGMA journal_mode=" + mode).fetchone()[0] == mode
    for _ in range(60):
        binding = dict(case.binding(), review_id=uuid4().hex)
        task = case.agents.submit_dot("reviewer", case.goal, binding)["id"]
        if scenario == "released":
            assert case.agents.cancel(task)
            continue
        case.begin_call(task)
        with patch("nexus.agent_usage.monotonic_ns", side_effect=[0, 2_000_000]):
            with measure(case.agents, task, 512) as observe:
                observe(20, 2)
        assert case.agents.transition(task, "running", "completed", "ação"*1000,
                                      dot_review=binding["review_id"])
    with closing(case.projects.connect()) as db, db:
        count = db.execute("SELECT count(*) FROM strategic_events").fetchone()[0]
        db.executemany("""INSERT INTO strategic_events(project_id,task_key,action,timestamp)
                          VALUES(?,NULL,'paused',datetime('now'))""", [(case.project,)]*(2000-count))
        if scenario == "incomplete":
            # The real task trigger keeps only the newest 2,000 events.
            # 1,970 unrelated inserts leave ten complete three-event traces.
            db.executemany("""INSERT INTO agent_tasks VALUES
                              (?,'planner','Synthetic','cancelled',NULL,datetime('now'))""",
                           ((str(uuid4()),) for _ in range(1970)))
            assert db.execute("SELECT count(*) FROM agent_execution_events").fetchone()[0] == 2000
            db.execute("DELETE FROM agent_inference_usage")


def _reference(case, scenario):
    report = case.report()
    dots = report["advisory"]
    budget = report["dot_budget"]
    group, = report["specialist_audit"]["groups"]
    assert report["specialist_audit"]["issue"] is None
    assert not report["authorization_to_execute"] and report["invalid_bindings"] == 0
    assert report["window_limited"] and len(dots) == 50
    assert report["advisory_budget"]["remaining"] == 0 and group["admitted"] == 60
    released = 60 if scenario == "released" else 0
    assert budget["released"] == group["released"] == group["cancelled"] == released
    assert budget["held"] == group["held"] == 0
    assert budget["tokens"]["used"] == group["tokens"] == (60-released)*22
    assert budget["wall_us"]["used"] == group["wall_us"] == (60-released)*2000
    assert group["completed"] == group["measured"] == 60-released
    assert group["trace_gaps"] == (50 if scenario == "incomplete" else 0)
    assert sum("reservation_release" in d for d in dots) == (50 if released else 0)
    assert sum("usage" in d for d in dots) == (50 if scenario == "complete" else 0)
    assert sum(bool(d["receipt_sha256"]) for d in dots) == {
        "complete": 50, "incomplete": 10, "released": 0}[scenario]
    assert all(not d["receipt_sha256"] for d in dots if not d["trace_complete"])
    return report


def _memory(case, reference):
    publish = case.g.authorized_publication
    live = []

    def sample(*args):
        live.append(tracemalloc.get_traced_memory()[0])
        return publish(*args)

    assert not tracemalloc.is_tracing()
    peaks = []
    with patch.object(case.g, "authorized_publication", sample):
        for _ in range(5):
            gc.collect()
            tracemalloc.start()
            try:
                result = case.report()
                peaks.append(tracemalloc.get_traced_memory()[1])
            finally:
                tracemalloc.stop()
            assert result == reference
            del result
    assert len(live) == len(peaks)
    return dict(peak_python_bytes=median(peaks), before_authorization_bytes=median(live))


def _timing(case, reference):
    spans, calls = [], []

    class Reader(sqlite3.Connection):
        def execute(self, sql, *args, **kwargs):
            if sql == "BEGIN":
                self.start = monotonic_ns()
            return super().execute(sql, *args, **kwargs)

        def close(self):
            super().close()
            spans.append((monotonic_ns()-self.start)/1e6)

    def connect():
        db = sqlite3.connect(case.projects.path, timeout=.5, factory=Reader)
        db.row_factory = sqlite3.Row
        return db

    with patch.object(case.projects, "connect", connect):
        for _ in range(20):
            start = monotonic_ns()
            report = case.report()
            calls.append((monotonic_ns()-start)/1e6)
            assert report == reference
    assert len(spans) == len(calls)
    return dict(transaction_ms=median(spans), call_ms=median(calls))


def _writer(case, other, mode, reference):
    # Force the first commit exactly after detail() took a read lock. A failed
    # COMMIT keeps the writer transaction open. Resume capture before retrying.
    original = project_evidence.capture
    durations = []
    busy = 0
    with ThreadPoolExecutor(max_workers=1) as pool, closing(
            sqlite3.connect(case.projects.path, timeout=0)) as writer:
        for _ in range(20):
            ready, resume = Event(), Event()

            def hold(db, state):
                assert db.in_transaction
                ready.set()
                assert resume.wait(10)
                return original(db, state)

            with patch.object(project_evidence, "capture", hold):
                future = pool.submit(case.report)
                try:
                    assert ready.wait(10)
                    writer.execute("PRAGMA busy_timeout=0")
                    writer.execute("BEGIN IMMEDIATE")
                    changed = writer.execute("UPDATE strategic_projects SET updated_at=? WHERE id=?",
                                             (datetime.now(timezone.utc).isoformat(), other))
                    assert changed.rowcount == 1
                    start = monotonic_ns()
                    try:
                        writer.commit()
                    except sqlite3.OperationalError as exc:
                        if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                            raise
                        assert writer.in_transaction
                        busy += 1
                        writer.execute("PRAGMA busy_timeout=2000")
                        resume.set()
                        writer.commit()
                    durations.append((monotonic_ns()-start)/1e6)
                finally:
                    resume.set()
                assert future.result(timeout=10) == reference
        assert busy == (20 if mode == "delete" else 0)
        assert writer.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not writer.execute("PRAGMA foreign_key_check").fetchall()
    return dict(busy_first_commit=busy, commits=len(durations), commit_ms=median(durations),
                commit_p95_ms=sorted(durations)[18])


def run(mode, scenario):
    case = ProjectDotTests()
    case.setUp()
    try:
        other = case.project
        _populate(case, mode, scenario)
        reference = _reference(case, scenario)
        assert case.report() == reference
        return dict(mode=mode, scenario=scenario, **_timing(case, reference),
                    **_memory(case, reference), **_writer(case, other, mode, reference))
    finally:
        case.agents.close()
        case.doCleanups()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    for mode in ("delete", "wal"):
        for scenario in ("complete", "incomplete", "released"):
            print(json.dumps(run(mode, scenario)), flush=True)
