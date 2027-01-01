"""R23. Compare the shared snapshot SQL on disposable fixtures only.

Run from apps/backend with PYTHONPATH=. python tests/test_guardian_read_cost.py
The real store accepts neither experimental index. Never open one as a controller.
"""
import ast
from contextlib import closing
import inspect
import json
from pathlib import Path
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from textwrap import dedent
from time import perf_counter_ns

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_storage import open_guardian, provision_guardian
from nexus.schema_objects import initialize_domain


def _snapshot_sql():
    tree = ast.parse(dedent(inspect.getsource(RuntimeGuardian._shared_snapshot)))
    # Fail visibly if the production statement changes shape.
    sql, = (node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
            and isinstance(node.value, str) and node.value.startswith("SELECT ")
            and "guardian_audit" in node.value)
    return sql


SQL = _snapshot_sql()
INDEXES = {
    "base": None,
    "partial": ("CREATE INDEX trial_control ON guardian_audit(id) "
                "WHERE action IN ('guardian.stop','guardian.resume') AND decision='allow'"),
    "full": "CREATE INDEX trial_full ON guardian_audit(action,decision,id)",
}
INSERT = ("INSERT INTO guardian_audit(timestamp,action,decision) "
          "VALUES ('2027-01-01T00:00:00.000000+00:00',?,?)")
READS = (("projects.read", "allow"), ("agents.read", "allow"))
POLICY = Policy(frozenset({"projects.read", "guardian.stop", "guardian.resume"}))


def _append(db, count):
    db.executemany(INSERT, (READS[i % 2] for i in range(count)))


def _instructions(db, expected):
    steps = 0

    def increment():
        nonlocal steps
        steps += 1
        return 0

    db.set_progress_handler(increment, 1)
    try:
        result = db.execute(SQL).fetchone()
    finally:
        db.set_progress_handler(None, 0)
    assert result == expected
    return steps


@pytest.mark.parametrize("ddl", INDEXES.values(), ids=INDEXES)
def test_snapshot_semantics(ddl):
    with closing(sqlite3.connect(":memory:")) as db:
        initialize_domain(db, "guardian")
        if ddl:
            db.execute(ddl)
        assert _instructions(db, (0, 0)) > 0
        _append(db, 7204)
        assert db.execute(SQL).fetchone() == (0, 0)
        # Deliberate gaps and equal timestamps. Only allowed controls advance generation.
        generation = stopped = 0
        for key, action, decision in (
            (7210, "guardian.stop", "allow"),
            (7211, "guardian.resume", "deny"),
            (7215, "guardian.resume", "allow"),
            (7218, "guardian.stop", "deny"),
            (7219, "guardian.stop.extra", "allow"),
            (7220, "guardian.resume", "approval_required"),
            (7230, "guardian.stop", "allow"),
        ):
            db.execute("INSERT INTO guardian_audit VALUES (?, 'same', ?, ?)",
                       (key, action, decision))
            if action in ("guardian.stop", "guardian.resume") and decision == "allow":
                generation, stopped = key, int(action == "guardian.stop")
                db.execute("UPDATE guardian_state SET stopped=? WHERE id=1", (stopped,))
            assert db.execute(SQL).fetchone() == (stopped, generation)
        _append(db, 7204)
        db.commit()
        db.execute("ANALYZE")
        assert _instructions(db, (1, 7230)) > 0
        db.execute(INSERT, ("guardian.resume", "allow"))
        db.execute("UPDATE guardian_state SET stopped=0 WHERE id=1")
        assert db.execute(SQL).fetchone() == (0, 14435)
        db.rollback()
        assert db.execute(SQL).fetchone() == (1, 7230)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


def _provision(tmp_path):
    source, root = tmp_path.resolve() / "legacy", tmp_path.resolve() / "security"
    source.mkdir(mode=0o700)
    root.mkdir(mode=0o700)
    legacy = source / "fixture.db"
    legacy.touch(mode=0o600)
    RuntimeGuardian(legacy, POLICY)
    with closing(sqlite3.connect(legacy)) as db, db:
        _append(db, 7204)
    return root, provision_guardian(root, legacy, POLICY, confirmed_quiesced=True)


@pytest.mark.parametrize("ddl", [INDEXES["partial"], INDEXES["full"]], ids=["partial", "full"])
def test_official_open_rejects_extra_index(tmp_path, ddl):
    root, controller = _provision(tmp_path)
    path = controller.path
    del controller
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(ddl)
    with pytest.raises(ValueError, match="Unexpected shared security database objects"):
        open_guardian(root, POLICY)


def test_canonical_stop_resume_revokes_previous_epoch(tmp_path):
    root, controller = _provision(tmp_path)
    reader = open_guardian(root, POLICY)
    assert reader.status()["stopped"]
    controller.set_stopped(False)
    reader.require("projects.read")
    epoch, generation = reader.epoch, reader.stop_generation()
    with reader.authorized_publication(epoch, ("projects.read",)):
        assert generation == 7206
    controller.set_stopped(True)
    assert reader.status()["stopped"]
    with pytest.raises(PermissionError):
        reader.require("projects.read")
    assert reader.stop_generation() == generation + 2
    controller.set_stopped(False)
    assert not reader.status()["stopped"]
    assert reader.stop_generation() == generation + 4
    with pytest.raises(PermissionError, match="Publication revoked"):
        with reader.authorized_publication(epoch, ("projects.read",)):
            pytest.fail("stale publication")
    reader.require("projects.read")
    # Both controls can occur between two reads. The running flag alone is insufficient.
    epoch = reader.epoch
    controller.set_stopped(True)
    controller.set_stopped(False)
    with pytest.raises(PermissionError, match="Publication revoked"):
        with reader.authorized_publication(epoch, ("projects.read",)):
            pytest.fail("missed stop/resume")


def _timing(db, expected):
    # The progress callback must never be active during wall-clock sampling.
    assert db.execute(SQL).fetchone() == expected
    samples = []
    for _ in range(40):
        start = perf_counter_ns()
        result = db.execute(SQL).fetchone()
        samples.append(perf_counter_ns() - start)
        assert result == expected
    return {"median_us": median(samples) / 1000, "p95_us": sorted(samples)[37] / 1000}


def _trial(rows, variant, position):
    with TemporaryDirectory() as folder, closing(
        sqlite3.connect(Path(folder) / "synthetic.db")
    ) as db:
        initialize_domain(db, "guardian")
        controls = (("guardian.stop", "allow"), ("guardian.resume", "allow"))
        if position == "dense":
            db.executemany(INSERT, (controls[i % 2] for i in range(rows)))
        elif position == "old":
            db.executemany(INSERT, controls)
        _append(db, rows)
        if position == "recent":
            db.executemany(INSERT, controls)
        db.commit()
        expected = (0, {"none": 0, "old": 2, "recent": rows + 2, "dense": rows}[position])
        size = db.execute("PRAGMA page_size").fetchone()[0]
        pages = db.execute("PRAGMA page_count").fetchone()[0]
        ddl = INDEXES[variant]
        start = perf_counter_ns()
        if ddl:
            db.execute(ddl)
        build = perf_counter_ns() - start
        growth = db.execute("PRAGMA page_count").fetchone()[0] - pages
        plan = [r[3] for r in db.execute("EXPLAIN QUERY PLAN " + SQL)]
        steps = _instructions(db, expected)
        timing = _timing(db, expected)
        db.execute("ANALYZE")
        analyzed = _instructions(db, expected)
        start = perf_counter_ns()
        with db:
            _append(db, 5000)
        write = perf_counter_ns() - start
        assert db.execute(SQL).fetchone() == expected
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        return dict(rows=rows, position=position, variant=variant, plan=plan,
                    steps=steps, analyzed_steps=analyzed, **timing,
                    index_bytes=growth * size, build_ms=build / 1e6 if ddl else 0,
                    append_5000_ms=write / 1e6)


def test_cost_probe_checks_result_before_and_after_statistics():
    for variant in INDEXES:
        trial = _trial(256, variant, "dense")
        assert trial["plan"]
        assert trial["steps"] > 0 and trial["analyzed_steps"] > 0


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    print(json.dumps({"sqlite": sqlite3.sqlite_version}))
    for count in (0, 7204, 14404, 100000):
        for position in ("none", "old", "recent", "dense"):
            for variant in INDEXES:
                print(json.dumps(_trial(count, variant, position)))
