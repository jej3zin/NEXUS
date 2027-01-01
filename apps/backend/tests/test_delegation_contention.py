"""R24. Exercise concurrent delegation reports and external stop on disposable stores.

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
    assert read(reader, key) == reference
    pipe.send("ready")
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
    assert _recv(jobs[0][2]) == "go"
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [pool.submit(_stream, store, reader, *job) for job in jobs]
        for future in futures:
            future.result(timeout=90)


def _held(path, security, jobs):
    # Suspend one fully assembled report before the real publication lease.
    (key, reference, pipe), = jobs
    reader = open_guardian(security, READ)
    store = ProjectStore(path)
    original = project_evidence.evidence

    def hold(*args):
        report = original(*args)
        assert report == reference
        pipe.send("ready")
        assert _recv(pipe) == "resumed"
        return report

    with patch.object(project_evidence, "evidence", hold):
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
        # ProjectStore startup performs recovery writes. Finish it in each
        # service before holding a project read transaction open.
        streams, leaders = [], []
        for group in groups:
            pipes = stack.enter_context(_process(_service, path, security, group))
            assert _recv(pipes[0]) == "initialized"
            leaders.append(pipes[0])
            streams.extend(pipes)
        held, = stack.enter_context(_process(_held, path, security, reports[:1]))
        assert _recv(held) == "ready"
        for pipe in leaders:
            pipe.send("go")
        for pipe in streams:
            assert _recv(pipe) == "ready"
        start = monotonic_ns()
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


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    for rows in (0, 100000):
        for mode in ("single", "shared", "independent"):
            print(json.dumps(_run(mode, rows, 10)), flush=True)
