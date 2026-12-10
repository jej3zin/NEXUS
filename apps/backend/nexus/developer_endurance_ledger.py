"""Private, bounded G6 run ledger, independent of application rollback data.

Records are observations, not execution grants. Never store approval tokens,
arbitrary commands, model output, or user data. One immutable intent and at
most one terminal outcome per run; an interrupted run cannot be resumed.
"""
from contextlib import contextmanager
from dataclasses import asdict
import hashlib
import os
import json
from pathlib import Path
import re
import secrets
import time

from nexus.developer_endurance import EndurancePlan, validate_completion
from nexus.guardian_storage import _canonical
from nexus.history_evidence import read_private, parse_history

MAX_RECORD = 16384
TERMINAL = frozenset({"completed", "failed", "interrupted", "cancelled"})


def _hex(value, length):
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{"+str(length)+r"}", value) is None:
        raise ValueError("Invalid G6 ledger identity")
    return value


@contextmanager
def _directory(managed):
    managed = Path(managed)
    root = managed/"endurance"
    ledger = root/"ledger"
    for path in (managed, root, ledger):
        expected = _canonical(path, True)
    fd = os.open(ledger, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        actual = os.fstat(fd)
        if (actual.st_dev, actual.st_ino) != (expected.st_dev, expected.st_ino):
            raise PermissionError("G6 ledger directory replaced")
        yield fd
    finally:
        os.close(fd)


def _publish(fd, name, record):
    raw = (json.dumps(record, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)+"\n").encode("ascii")
    if len(raw) > MAX_RECORD:
        raise ValueError("G6 ledger record too large")
    temp = ".g6-"+secrets.token_hex(16)
    try:
        handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=fd)
        with os.fdopen(handle, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        # Publish without overwrite; a crash before link leaves no valid
        # record, and a crash after link never permits a second outcome.
        os.link(temp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        os.unlink(temp, dir_fd=fd)
        os.fsync(fd)
    finally:
        try:
            os.unlink(temp, dir_fd=fd)
        except FileNotFoundError:
            pass


def _intent(fd, run_id):
    _hex(run_id, 32)
    raw = read_private(fd, run_id+".intent.json", MAX_RECORD)
    row = parse_history(raw)
    if (not isinstance(row, dict) or set(row) != {"version", "run_id", "plan", "scope", "created_ns"}
            or type(row["version"]) is not int or row["version"] != 1
            or row["run_id"] != run_id or type(row["created_ns"]) is not int
            or row["created_ns"] <= 0 or not isinstance(row["plan"], dict)):
        raise ValueError("Invalid G6 intent")
    plan = EndurancePlan(**row["plan"])
    if row["scope"] != plan.scope():
        raise ValueError("G6 intent scope mismatch")
    return row, plan, hashlib.sha256(raw).hexdigest()


def record_intent(managed, run_id, plan):
    """Publish under exclusive admission, before marker or service launch."""
    _hex(run_id, 32)
    if type(plan) is not EndurancePlan:
        raise ValueError("Expected fixed G6 plan")
    with _directory(managed) as fd:
        _publish(fd, run_id+".intent.json", {
            "version": 1, "run_id": run_id, "plan": asdict(plan),
            "scope": plan.scope(), "created_ns": time.time_ns(),
        })


def _validate_evidence(row, plan, run_id):
    if (type(row) is not dict or set(row) != {
            "protocol", "run_id", "scope", "release_sha", "mode",
            "elapsed_ms", "rounds", "samples", "exact_matches", "state",
            "integration_allowed"}
            or row["protocol"] != "g6-v1" or row["run_id"] != run_id
            or row["release_sha"] != plan.release_sha or row["mode"] != plan.mode
            or row["state"] != "observations_validated"
            or row["integration_allowed"] is not False
            or type(row["elapsed_ms"]) is not int
            or not 0 <= row["elapsed_ms"] <= plan.timeout_seconds * 1000):
        raise ValueError("Invalid G6 evidence summary")
    validate_completion(plan, run_id=run_id, observed_scope=row["scope"],
                        elapsed_seconds=row["elapsed_ms"]/1000,
                        rounds=row["rounds"], samples=row["samples"],
                        exact_matches=row["exact_matches"], pass_event=plan.pass_event,
                        exit_code=0, continuous=True, cleanup_verified=True,
                        integrity_verified=True)


def _validate_terminal(row, run_id, intent_digest, plan):
    if (not isinstance(row, dict) or set(row) != {
            "version", "run_id", "intent_sha256", "state", "finished_ns",
            "evidence_sha256", "evidence", "integration_allowed"}
            or type(row["version"]) is not int or row["version"] != 1
            or row["run_id"] != run_id or row["intent_sha256"] != intent_digest
            or type(row["state"]) is not str or row["state"] not in TERMINAL
            or type(row["finished_ns"]) is not int or row["finished_ns"] <= 0
            or row["integration_allowed"] is not False):
        raise ValueError("Invalid G6 terminal outcome")
    if row["state"] == "completed":
        _hex(row["evidence_sha256"], 64)
        _validate_evidence(row["evidence"], plan, run_id)
        raw = json.dumps(row["evidence"], sort_keys=True, separators=(",", ":")).encode("ascii")
        if hashlib.sha256(raw).hexdigest() != row["evidence_sha256"]:
            raise PermissionError("G6 evidence digest mismatch")
    elif row["evidence_sha256"] is not None or row["evidence"] is not None:
        raise ValueError("Noncompleted G6 run cannot claim success evidence")


def record_completion(managed, run_id, result):
    """Persist trusted supervisor summary atomically with its terminal receipt."""
    with _directory(managed) as fd:
        _, plan, digest = _intent(fd, run_id)
        if type(result) is not dict:
            raise ValueError("Expected supervisor result")
        evidence = dict(result)
        elapsed = evidence.pop("elapsed_seconds", None)
        if (type(elapsed) not in (int, float)
                or not plan.minimum_seconds <= elapsed <= plan.timeout_seconds):
            raise ValueError("Invalid G6 elapsed duration")
        evidence["elapsed_ms"] = round(elapsed * 1000)
        _validate_evidence(evidence, plan, run_id)
        raw = json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode("ascii")
        row = {"version": 1, "run_id": run_id, "intent_sha256": digest,
               "state": "completed", "finished_ns": time.time_ns(),
               "evidence": evidence, "evidence_sha256": hashlib.sha256(raw).hexdigest(),
               "integration_allowed": False}
        _validate_terminal(row, run_id, digest, plan)
        _publish(fd, run_id+".terminal.json", row)
        return row


def record_terminal(managed, run_id, *, state, evidence_sha256=None):
    """Trusted caller records terminal outcome after checking run cleanup.

    Completed requires a digest of supervisor-validated evidence, never a
    user-supplied success assertion. An outcome is not release certification.
    """
    if state == "completed" or evidence_sha256 is not None:
        raise ValueError("Completion requires persisted supervisor evidence")
    with _directory(managed) as fd:
        _, plan, digest = _intent(fd, run_id)
        row = {"version": 1, "run_id": run_id, "intent_sha256": digest,
               "state": state, "finished_ns": time.time_ns(),
               "evidence_sha256": None, "evidence": None, "integration_allowed": False}
        _validate_terminal(row, run_id, digest, plan)
        _publish(fd, run_id+".terminal.json", row)
        return row


def _read_run(fd, run_id):
    intent, plan, digest = _intent(fd, run_id)
    try:
        raw = read_private(fd, run_id+".terminal.json", MAX_RECORD)
    except FileNotFoundError:
        terminal = None
    else:
        terminal = parse_history(raw)
        _validate_terminal(terminal, run_id, digest, plan)
    return {"intent": intent, "terminal": terminal, "integration_allowed": False}


def read_run(managed, run_id):
    """Read one exact run, with no side effects or authority."""
    with _directory(managed) as fd:
        return _read_run(fd, run_id)


MAX_LEDGER_ENTRIES = 2048
RECENT_LIMIT = 20


def recent_runs(managed, *, check=lambda: None):
    """Bound discovery and return latest intents, not a live service snapshot.

    Enumerate private ledger names only. Missing, malformed or oversized
    ledgers are unavailable, never silently reported as empty. A concurrent
    publication may appear on the next poll; no global snapshot is claimed.
    """
    with _directory(managed) as fd:
        candidates = []
        with os.scandir(fd) as entries:
            for count, entry in enumerate(entries, 1):
                if count > MAX_LEDGER_ENTRIES:
                    raise ValueError("G6 ledger discovery capacity exceeded")
                check()
                match = re.fullmatch(r"([0-9a-f]{32})\.intent\.json", entry.name)
                if match is None:
                    continue
                run_id = match[1]
                intent, _, _ = _intent(fd, run_id)
                candidates.append((intent["created_ns"], run_id))
        candidates.sort(reverse=True)
        records = []
        for _, run_id in candidates[:RECENT_LIMIT]:
            check()
            records.append(_read_run(fd, run_id))
        check()
        return {"records": records, "has_more": len(candidates) > RECENT_LIMIT}


def require_pretest(managed, plan, *, check=lambda: None):
    """Require validated 8h evidence for the exact 72h candidate."""
    if type(plan) is not EndurancePlan:
        raise ValueError("Expected fixed G6 plan")
    check()
    if plan.mode == "72h":
        _require_completed(managed, plan, "8h", check)


def require_prior_pilot(managed, plan, *, check=lambda: None):
    """Long modes require a completed pilot of the same release and model tree."""
    if type(plan) is not EndurancePlan:
        raise ValueError("Expected fixed G6 plan")
    check()
    if plan.mode != "pilot":
        _require_completed(managed, plan, "pilot", check)


def _require_completed(managed, plan, mode, check):
    # Evidence only; never an execution grant. Scan the bounded full ledger.
    expected = EndurancePlan(plan.release_sha, plan.release_digest,
                             plan.model_store_digest, mode)
    with _directory(managed) as fd:
        with os.scandir(fd) as entries:
            for count, entry in enumerate(entries, 1):
                if count > MAX_LEDGER_ENTRIES:
                    raise ValueError("G6 ledger discovery capacity exceeded")
                check()
                match = re.fullmatch(r"([0-9a-f]{32})\.intent\.json", entry.name)
                if match is None:
                    continue
                _, candidate, _ = _intent(fd, match[1])
                if candidate != expected:
                    continue
                row = _read_run(fd, match[1])
                terminal = row["terminal"]
                if terminal is not None and terminal["state"] == "completed":
                    check()
                    return
    raise PermissionError("Matching completed G6 " + mode + " prerequisite required")
