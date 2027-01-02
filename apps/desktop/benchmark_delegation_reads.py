"""Replay a measured count of desktop reads on disposable SQLite databases."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import statistics
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns

from smoke_delegation_isolation import seed


def replay(store, project, security, reads):
    from nexus.guardian import Policy, RuntimeGuardian

    security.touch(mode=0o600, exist_ok=False)
    policy = Policy(frozenset({"projects.read", "agents.read"}))
    RuntimeGuardian(security, policy)
    guardian = RuntimeGuardian(security, policy, shared_control=True)
    initial = security.stat().st_size
    samples = []
    reference = None
    cpu = process_time_ns()
    start = perf_counter_ns()
    for _ in range(reads):
        sent = perf_counter_ns()
        report = store.delegation_evidence(guardian, project)
        samples.append(perf_counter_ns() - sent)
        if reference is None:
            reference = report
        elif report != reference:
            raise AssertionError("Unexpected change in the fixture")
    elapsed = perf_counter_ns() - start
    cpu = process_time_ns() - cpu
    with closing(sqlite3.connect(security)) as db:
        rows = dict(db.execute("SELECT action,count(*) FROM guardian_audit GROUP BY action"))
        if rows != {"projects.read": reads, "agents.read": reads}:
            raise AssertionError("Unexpected access accounting")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise AssertionError("Invalid disposable access log")
    return dict(reads=reads, audit_rows=sum(rows.values()), growth_bytes=security.stat().st_size-initial,
                elapsed_ms=elapsed/1e6, cpu_ms=cpu/1e6, median_ms=statistics.median(samples)/1e6,
                p95_ms=sorted(samples)[(95*reads-1)//100]/1e6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("counts", nargs="+", type=int)
    args = parser.parse_args()
    if any(not 1 <= count <= 10000 for count in args.counts):
        parser.error("Expected 1 to 10000 reads per run")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from nexus.projects import ProjectStore
    from nexus.schema import check_schema

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root / "fixture.db"
        project, _ = seed(path)
        store = ProjectStore(path)
        for i, count in enumerate(args.counts):
            print(json.dumps(replay(store, project, root / f"audit-{i}.db", count)), flush=True)
        check_schema(path)


if __name__ == "__main__":
    main()
