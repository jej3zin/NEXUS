#!/usr/bin/env python3
"""Synthetic-only storage organization/recovery qualification.

No input paths, no live database, no model inference, no production apply.
All artifacts are generated inside a new private TemporaryDirectory.
"""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import sqlite3
import stat
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/backend"))
from nexus.agents import AgentTasks
from nexus.dot_dispatch import (PERMISSION_ACTIONS, binding_for, list_permissions,
                                require_permission, revoke_permission)
from nexus.dot_permissions_persistent import issue, REVOKE
from nexus.guardian import Policy
from nexus.guardian_storage import provision_guardian, open_guardian
from nexus.schema import initialize_schema, check_schema
from nexus.storage_plan import preview, digest

PAYLOAD = b"NEXUS R4d generated workspace artifact\n"
MODEL_FIXTURE = b"synthetic model reference, not an actual weight\n"
RESERVE = 1024 * 1024


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def fingerprint(path):
    info = path.stat()
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, hash_file(path))


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    sync_dir(path.parent)


def check_exact(path, data, identity=None):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
            and info.st_mode & 0o077 == 0 and info.st_size == len(data)
            and (identity is None or (info.st_dev, info.st_ino) == identity)
            and path.read_bytes() == data, "Unexpected synthetic artifact identity/content")
    return (info.st_dev, info.st_ino)


def remove_exact(path, data, identity=None):
    check_exact(path, data, identity)
    path.unlink()
    sync_dir(path.parent)


def binding(g, key=None):
    receipt = {"agent":"reviewer", "provider":"ollama", "model":"fixture:local@"+"a"*64,
               "skill":None, "goal_sha256":sha256(b"synthetic review only").hexdigest(),
               "agent_revision":0, "model_revision":1, "guardian_epoch":g.epoch,
               "review_only":True, "authorization_to_execute":False,
               "queued":False, "inference_executed":False}
    return binding_for(g, receipt, "b"*32, key)


def backup_database(src, dst, *, new=False):
    if new:
        fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        os.close(fd)
    with closing(sqlite3.connect(src.as_uri()+"?mode=ro", uri=True, timeout=1)) as a, \
            closing(sqlite3.connect(dst.as_uri()+"?mode=rw", uri=True, timeout=1)) as b:
        a.backup(b)
        require(b.execute("PRAGMA quick_check").fetchall() == [("ok",)], "SQLite backup integrity")
    with dst.open("rb") as stream:
        os.fsync(stream.fileno())
    sync_dir(dst.parent)


def qualify():
    # TemporaryDirectory is the only source of a fixture root. No caller can
    # supply a source, target, plan JSON, model, DB, or security path.
    with tempfile.TemporaryDirectory(prefix="nexus-r4d-synthetic-") as temporary:
        root = Path(temporary).resolve(strict=True)
        release = "a"*40
        application = root/"managed"/"state"/release/"nexus"/"foundation"
        application.mkdir(parents=True, mode=0o700)
        security, models, workspace, target = (root/name for name in
                                                ("security","models","workspace","target"))
        for directory in (security, models, workspace, target):
            directory.mkdir(mode=0o700)
        source, dummy = workspace/"artifact.txt", models/"opaque.bin"
        write_new(source, PAYLOAD)
        write_new(dummy, MODEL_FIXTURE)
        source_before, model_before = fingerprint(source), fingerprint(dummy)
        db = application/"nexus.db"
        initialize_schema(db)
        store = AgentTasks(db)
        policy = Policy(allowed=frozenset(PERMISSION_ACTIONS) |
                        {"guardian.read", "guardian.stop", "guardian.resume"})
        guardian = provision_guardian(security, db, policy, confirmed_quiesced=True)
        guardian.set_stopped(False)
        with guardian.authorized_publication(guardian.epoch, PERMISSION_ACTIONS):
            key = issue(guardian, store, binding(guardian))
        require_permission(guardian, key, binding(guardian, key), store=store)
        snapshot = root/"application-snapshot.sqlite"
        backup_database(db, snapshot, new=True)
        snapshot_hash = hash_file(snapshot)
        db_identity = (db.stat().st_dev, db.stat().st_ino)

        def plan():
            value = preview(plan_root=str(target), reserve_bytes=RESERVE,
                            requested_bytes=len(PAYLOAD), foundation_root=str(application),
                            ollama_root=str(models), workspace_root=str(workspace),
                            env={"NEXUS_MANAGED_RELEASE": release,
                                 "NEXUS_GUARDIAN_ROOT": str(security)})
            claimed = value.pop("plan_sha256")
            require(digest(value) == claimed, "Exact preview identity")
            require(value["migration_authorized"] is False and value["apply_supported"] is False,
                    "Preview must not grant execution")
            require(value["logical_domains"]["guardian"]["location"] == "guardian_db",
                    "Independent security boundary lost")
            return value, claimed

        # An occupied destination must not be overwritten, even in fixtures.
        slot = target/"Workspaces"
        slot.mkdir(mode=0o700)
        marker = slot/"existing.txt"
        write_new(marker, b"existing fixture")
        value, _ = plan()
        require(value["status"] == "blocked" and
                {"namespace":"Workspaces", "reason":"target_slot_not_absent"} in value["target_conflicts"],
                "Existing slot not blocked")
        remove_exact(marker, b"existing fixture")
        slot.rmdir()
        sync_dir(target)
        print("PASS: existing candidate conflict denied; original fixture preserved", flush=True)

        value, before_plan = plan()
        require(value["status"] == "preview_only", "Synthetic preview blocked")
        staged = target/".fixture-stage"
        committed = target/".fixture-receipt.json"
        output = slot/"artifact.txt"

        # Actual abrupt process termination after the staged payload is durable,
        # before any candidate slot or receipt. Child never touches live data.
        pid = os.fork()
        if pid == 0:
            try:
                staged.mkdir(mode=0o700)
                write_new(staged/"artifact.txt", source.read_bytes())
                sync_dir(target)
                os.kill(os.getpid(), signal.SIGKILL)
            finally:
                os._exit(98)
        _, status = os.waitpid(pid, 0)
        require(os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGKILL,
                "Expected child SIGKILL")
        require(not slot.exists() and not committed.exists(), "Partial candidate published")
        check_exact(staged/"artifact.txt", PAYLOAD)
        remove_exact(staged/"artifact.txt", PAYLOAD)
        staged.rmdir()
        sync_dir(target)
        require(fingerprint(source) == source_before, "Original changed after crash")
        print("PASS: staged child SIGKILL; no published candidate; exact staged cleanup", flush=True)

        # A second failure occurs later: the candidate file exists, but
        # there is no receipt. Remove only our known synthetic orphan, then
        # start from a fresh preview. The slot is not a committed result.
        value, _ = plan()
        require(value["status"] == "preview_only", "Fresh synthetic preview blocked")
        pid = os.fork()
        if pid == 0:
            try:
                slot.mkdir(mode=0o700)
                sync_dir(target)
                write_new(output, source.read_bytes())
                os.kill(os.getpid(), signal.SIGKILL)
            finally:
                os._exit(98)
        _, status = os.waitpid(pid, 0)
        require(os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGKILL,
                "Expected publication child SIGKILL")
        require(not committed.exists(), "Receipt published before commit")
        value, _ = plan()
        require(value["status"] == "blocked", "Uncommitted slot not blocked")
        remove_exact(output, PAYLOAD)
        slot.rmdir()
        sync_dir(target)
        print("PASS: candidate child SIGKILL before receipt; orphan blocked and removed", flush=True)

        value, resumed_plan = plan()
        require(value["status"] == "preview_only", "Fresh synthetic preview blocked")
        # No overwrite: mkdir + exclusively created output. Publish the
        # synthetic receipt last; this is not a production apply mechanism.
        slot.mkdir(mode=0o700)
        sync_dir(target)
        write_new(output, source.read_bytes())
        output_identity = check_exact(output, PAYLOAD)
        receipt = {"fixture": True, "plan_sha256":resumed_plan,
                   "payload_sha256":hash_file(output), "production_authorized":False}
        receipt_bytes = json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode("ascii")
        write_new(committed, receipt_bytes)
        receipt_identity = check_exact(committed, receipt_bytes)
        require(fingerprint(source) == source_before and fingerprint(dummy) == model_before,
                "Original/model changed")
        require(not (target/"Models").exists() and not (target/"Guardian").exists(),
                "Model or security duplicated")
        print("PASS: exact synthetic candidate published; originals retained; no model/security copy", flush=True)

        # Revoke in the INDEPENDENT store, then use SQLite backup API to
        # restore the old application-only snapshot ON THE SAME inode.
        reopened = open_guardian(security, policy)
        require(revoke_permission(reopened, key, store=store), "Revocation failed")
        security_db = security/"guardian.db"
        independent_before = fingerprint(security_db)
        require(hash_file(snapshot) == snapshot_hash, "Application snapshot changed")
        backup_database(snapshot, db)
        require((db.stat().st_dev, db.stat().st_ino) == db_identity, "Application inode changed")
        require(fingerprint(security_db) == independent_before, "Guardian changed during restore")
        check_schema(db)
        restored = AgentTasks(db)
        with closing(restored.connect()) as conn:
            require(conn.execute("SELECT COUNT(*) FROM agent_dot_permissions WHERE id=?",
                                 (key,)).fetchone()[0] == 1, "Stale metadata not restored")
        fresh = open_guardian(security, policy)
        require(list_permissions(fresh, store=restored) == [], "Revoked consent restored")
        try:
            require_permission(fresh, key, binding(fresh, key), store=restored)
        except PermissionError:
            pass
        else:
            raise RuntimeError("Revoked consent accepted after rollback")
        require(bool(fresh.audit(action=REVOKE+key)), "Independent revocation audit missing")
        print("PASS: consistent application snapshot restored; independent revocation survives", flush=True)

        # Demonstrate rollback refuses changed candidate bytes rather than
        # erasing them. Restore our fixture bytes only for the second test.
        output.write_bytes(b"changed synthetic candidate")
        try:
            remove_exact(output, PAYLOAD, output_identity)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("Drifted candidate removed")
        require(output.read_bytes() == b"changed synthetic candidate", "Drifted bytes lost")
        output.write_bytes(PAYLOAD)
        with output.open("rb") as stream:
            os.fsync(stream.fileno())
        # Invalidate the receipt before removing the exact candidate artifact.
        remove_exact(committed, receipt_bytes, receipt_identity)
        remove_exact(output, PAYLOAD, output_identity)
        slot.rmdir()
        sync_dir(target)
        require(not slot.exists() and not committed.exists(), "Candidate rollback incomplete")
        require(fingerprint(source) == source_before and fingerprint(dummy) == model_before,
                "Original/model changed during rollback")
        print("PASS: drift refused; exact synthetic rollback; original and model preserved", flush=True)
        return {"synthetic":True, "plan_before_sha256":before_plan,
                "plan_retry_sha256":resumed_plan, "payload_sha256":sha256(PAYLOAD).hexdigest(),
                "source_preserved":True, "model_preserved":True, "guardian_revocation_preserved":True,
                "staging_child_crash_reaped":True, "publication_child_crash_reaped":True, "candidate_rolled_back":True,
                "production_qualified":False, "migration_authorized":False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print("SYNTHETIC STORAGE EVIDENCE:", json.dumps(qualify(), sort_keys=True))
    print("=== V1.3 R4d SYNTHETIC STORAGE RECOVERY PASS ===")


if __name__ == "__main__":
    main()
