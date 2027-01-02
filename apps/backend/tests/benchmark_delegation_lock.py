"""Run with PYTHONPATH=. python tests/benchmark_delegation_lock.py on either revision.

Only disposable synthetic stores. BEGIN to close is an upper bound on the
project read lock, not a measurement of file locks or end-to-end API latency.
"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic_ns
from uuid import uuid4

from test_delegation_contention import _fixture, READ, open_guardian
from test_project_audit_resilience import _project, _start, TOKENS, POLICY
from nexus.agents import AgentTasks
from nexus.guardian import RuntimeGuardian
from nexus.projects import ProjectStore
from nexus.schema import initialize_schema


def _measure(path, guardian, key, reference):
    store = ProjectStore(path)
    spans, elapsed = [], []

    class Reader(sqlite3.Connection):
        started = None

        def execute(self, sql, *args, **kwargs):
            if sql == "BEGIN":
                self.started = monotonic_ns()
            return super().execute(sql, *args, **kwargs)

        def close(self):
            super().close()
            if self.started is not None:
                spans.append((monotonic_ns() - self.started) / 1e6)

    def connect():
        db = sqlite3.connect(path.absolute().as_uri() + "?mode=rw", uri=True, factory=Reader, timeout=.5)
        db.row_factory = sqlite3.Row
        return db

    store.connect = connect
    for _ in range(22):
        start = monotonic_ns()
        result = store.delegation_evidence(guardian, key)
        elapsed.append((monotonic_ns() - start) / 1e6)
        assert result == reference
    assert len(spans) == len(elapsed)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()

    def summary(series):
        ordered = sorted(series[2:])  # 2 warmups, 20 samples, nearest-rank p95
        return {"median_ms": median(ordered), "p95_ms": ordered[18]}

    return {"transaction": summary(spans), "call": summary(elapsed)}


def _large_project(path):
    initialize_schema(path)
    read, goal, binding = _project(path, 60 * TOKENS)
    key = binding["project_ref"]["project_id"]
    with closing(AgentTasks(path)) as queue:
        for _ in range(60):
            _start(queue, goal, dict(binding, review_id=uuid4().hex), "completed")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE agent_tasks SET result=?", ("S" * 4000,))
        count = db.execute("SELECT count(*) FROM strategic_events").fetchone()[0]
        db.executemany("""INSERT INTO strategic_events(project_id,task_key,action,timestamp)
                          VALUES(?,NULL,'paused',datetime('now'))""", [(key,)] * (2000 - count))
    # Reopening pauses active projects. Establish the reference after recovery.
    reference = read(reopen=True)
    assert len(reference["advisory"]) == 50
    assert all(dot["receipt_sha256"] for dot in reference["advisory"])
    assert reference["specialist_audit"]["groups"][0]["completed"] == 60
    return key, reference


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    for series in range(1, 4):
        with TemporaryDirectory() as tmp:
            path, security, reports = _fixture(Path(tmp).resolve(), 100000)
            stats = _measure(path, open_guardian(security, READ), *reports[0])
            print(json.dumps(dict(series=series, shared_100k=stats)), flush=True)
        with TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "main.db"
            key, reference = _large_project(path)
            stats = _measure(path, RuntimeGuardian(path, POLICY), key, reference)
            print(json.dumps(dict(series=series, embedded_60=stats)), flush=True)
