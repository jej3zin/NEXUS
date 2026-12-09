"""Bounded evidence reader for one trusted G6 service invocation.

Not an execution grant or a certificate. The caller must supply the log from
its own private run directory, prove service exit/cleanup and verify inputs.
"""
import json
import math
import os
from pathlib import Path
import stat

from nexus.developer_endurance import EndurancePlan

MAX_BYTES = 128 * 1024 * 1024
MAX_LINE = 256 * 1024
MAX_EVENTS = 500_000
STEPS = ("selection", "agent", "planner", "chat", "embedding", "memory", "benchmark")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate G6 evidence field")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError("Nonfinite G6 evidence")


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _integer(value, expected):
    return type(value) is int and value == expected


def read_completion(plan, log, *, exit_code, check=lambda: None):
    if type(plan) is not EndurancePlan:
        raise ValueError("Expected fixed G6 plan")
    if type(exit_code) is not int or exit_code != 0:
        raise ValueError("G6 service did not exit successfully")
    check()
    path = Path(log)
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise PermissionError("Canonical G6 log required")
    root = path.parent.lstat()
    if root.st_uid != os.getuid() or root.st_mode & 0o077:
        raise PermissionError("Private G6 log directory required")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                or before.st_mode & 0o077 or before.st_nlink != 1
                or not 0 < before.st_size <= MAX_BYTES):
            raise PermissionError("Unsafe G6 log")
        result = _read(plan, stream, check)
        after = os.fstat(stream.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise PermissionError("G6 log changed during observation")
        check()
        return {**result, "exit_code": exit_code}


def _read(plan, stream, check):
    count = size = rounds = samples = exact = 0
    steps = []
    benchmark = False
    baseline = False
    root = summary = final = None
    last_elapsed = 0
    while True:
        if count % 128 == 0:
            check()
        raw = stream.readline(MAX_LINE + 1)
        if not raw:
            break
        size += len(raw)
        count += 1
        if (len(raw) > MAX_LINE or not raw.endswith(b"\n")
                or size > MAX_BYTES or count > MAX_EVENTS or final is not None):
            raise ValueError("Invalid G6 log boundary")
        row = json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid_constant)
        if type(row) is not dict:
            raise ValueError("Invalid G6 event")
        event = row.get("event")
        if count == 1:
            if (event != "root" or row.get("commit") != plan.release_sha
                    or not _integer(row.get("duration_seconds"), plan.minimum_seconds)
                    or not _integer(row.get("minimum_rounds"), plan.minimum_rounds)
                    or (not _integer(row.get("rounds"), 3) if plan.mode == "pilot"
                        else row.get("rounds") is not None)
                    or not isinstance(row.get("path"), str) or not row["path"].startswith("/")):
                raise ValueError("G6 root identity mismatch")
            root = row["path"]
            continue
        if summary is not None:
            if event != plan.pass_event:
                raise ValueError("Expected final G6 pass event")
        if event == "baseline":
            if baseline or count != 2:
                raise ValueError("Duplicate or misplaced G6 baseline")
            baseline = True
        elif not baseline:
            raise ValueError("Missing G6 baseline")
        elif event == "sample":
            samples += 1
        elif event in {"processes", "health", "hourly_summary"}:
            pass
        elif event == "step":
            if (not _integer(row.get("round"), rounds + 1)
                    or len(steps) >= len(STEPS) or row.get("label") != STEPS[len(steps)]
                    or not _number(row.get("seconds"))):
                raise ValueError("Invalid G6 step sequence")
            steps.append(row["label"])
        elif event == "benchmark":
            if (benchmark or steps != list(STEPS)
                    or not _integer(row.get("round"), rounds + 1)
                    or not _integer(row.get("exact"), 3)):
                raise ValueError("Invalid G6 benchmark")
            benchmark = True
            exact += 3
        elif event == "round_pass":
            elapsed = row.get("elapsed_seconds")
            if (not benchmark or not _integer(row.get("round"), rounds + 1)
                    or not _number(elapsed) or elapsed <= last_elapsed):
                raise ValueError("Invalid G6 round completion")
            rounds += 1
            last_elapsed = elapsed
            steps = []
            benchmark = False
        elif event == "endurance_summary":
            if (steps or benchmark or rounds < plan.minimum_rounds
                    or (plan.mode == "pilot" and rounds != 3)
                    or samples < rounds or exact != rounds * 3
                    or not _integer(row.get("rounds"), rounds)
                    or not _integer(row.get("samples"), samples)
                    or not _integer(row.get("benchmark_exact_matches"), exact)):
                raise ValueError("G6 summary disagrees with observed events")
            summary = row
        elif event == plan.pass_event:
            elapsed = row.get("elapsed_seconds")
            if (summary is None or row.get("root") != root
                    or not _integer(row.get("rounds"), rounds)
                    or not _number(elapsed)
                    or not max(last_elapsed, plan.minimum_seconds) <= elapsed <= plan.timeout_seconds):
                raise ValueError("Invalid G6 final event")
            final = elapsed
        else:
            raise ValueError("Unknown G6 event")
    if final is None:
        raise ValueError("G6 evidence incomplete")
    return {"observed_scope": plan.scope(), "elapsed_seconds": final,
            "rounds": rounds, "samples": samples, "exact_matches": exact,
            "pass_event": plan.pass_event}
