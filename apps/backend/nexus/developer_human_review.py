"""Human terminal review of exact local Git objects; historical evidence only."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from uuid import UUID, uuid4

from nexus.developer import DeveloperStore
from nexus.developer_access import managed_operation
from nexus.developer_patch import NAME, SHA, digest, snapshot
from nexus.developer_sandbox import workspace_lock
from nexus.developer_task_controller import open_managed_controller
from nexus.developer_workspace import GIT, OID, build_workspace, loose_objects

ACTION = "developer.review.record"
MAX_DIFF = 1024**2


def identity(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("Canonical review UUID required")
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def record_snapshot(db, key):
    row = db.execute(
        "SELECT d.kind,d.state,d.title,d.body,r.workspace,r.base_sha,r.head_sha "
        "FROM developer_records d LEFT JOIN developer_review_refs r ON r.record_id=d.id "
        "WHERE d.id=?", (key,)).fetchone()
    if row is None or tuple(row[:2]) != ("review", "open"):
        raise PermissionError("Open review record required")
    events = db.execute("SELECT id,event,created_at FROM developer_events WHERE record_id=? "
                        "ORDER BY id LIMIT 10001", (key,))
    history = hashlib.sha256()
    for count, event in enumerate(events, 1):
        if count > 10000:
            raise ValueError("Review history capacity exceeded")
        history.update(canonical(tuple(event)) + b"\n")
    return tuple(row), history.hexdigest()


def git_diff(stage, base, head):
    # Stage was reconstructed from verified loose objects; no source config,
    # hooks, external diff drivers, textconv, remote or working tree execution.
    env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LC_ALL": "C",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_SYSTEM": "/dev/null",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_ALLOW_PROTOCOL": "",
           "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}
    result = subprocess.run([*GIT, "-C", str(stage), "diff", "--no-ext-diff",
                             "--no-textconv", "--no-color", "--no-renames",
                             "--binary", "--full-index", base, head, "--"],
                            env=env, capture_output=True, check=True, timeout=10)
    if not result.stdout or len(result.stdout) > MAX_DIFF:
        raise ValueError("Empty or oversized review diff")
    return result.stdout


def review_record(root, guardian, key, workspace, branch, base, head, source, receipt,
                  *, confirm, channel="interactive-terminal"):
    if channel not in {"interactive-terminal", "interactive-native-gui"}:
        raise ValueError("Unsupported review channel")
    identity(key)
    if (not all(isinstance(n, str) and NAME.fullmatch(n) for n in (workspace, branch, source))
            or not branch.startswith("review-")
            or not all(isinstance(n, str) and OID.fullmatch(n) for n in (base, head))
            or base == head or not isinstance(receipt, str) or not SHA.fullmatch(receipt)):
        raise ValueError("Invalid exact review identity")
    root = Path(root)
    imports, workspaces = root / "source-imports", root / "workspaces"
    dbpath = root / "nexus.db"
    def connect():
        return sqlite3.connect(dbpath.as_uri()+"?mode=rw", uri=True, timeout=0.15)
    with managed_operation(root, guardian, approval_action=ACTION) as check, workspace_lock(imports), workspace_lock(workspaces):
        with closing(connect()) as db:
            db.execute("BEGIN")
            initial = record_snapshot(db, key)
        if initial[0][4:] not in {(None, None, None), (workspace, base, head)}:
            raise PermissionError("Record already bound to different references")
        files, dirs = snapshot(imports/source, receipt, check)
        objects = loose_objects(workspaces/workspace, base, check, review_branch=branch, review_head=head)
        directory_sha = digest(json.dumps(dirs, separators=(",", ":")).encode())
        with tempfile.TemporaryDirectory(prefix=".developer-human-review-", dir=root.parents[3]) as temp:
            stage = Path(temp)/"workspace"
            stage.mkdir(mode=0o700)
            built = build_workspace(stage, files, dirs, source, receipt, directory_sha, check,
                                    parent=base, objects=objects, review_branch=branch, reviewed_head=head)
            patch = git_diff(stage, base, head)
            evidence = {"version":1, "channel":channel, "record_id":key,
                        "workspace":workspace, "branch":branch, "base_sha":base, "head_sha":head,
                        "tree_sha":built["tree_sha"], "source":source, "source_receipt_sha256":receipt,
                        "directory_sha256":directory_sha, "diff_sha256":hashlib.sha256(patch).hexdigest(),
                        "record_sha256":digest(canonical(initial)), "authorization_to_execute":False}
            scope = "developer-human-review:" + digest(canonical(evidence))
            check()
            if confirm(scope, evidence, patch) is not True:
                raise PermissionError("Explicit human review confirmation required")
            check()
            if (snapshot(imports/source, receipt, check) != (files, dirs)
                    or loose_objects(workspaces/workspace, base, check, review_branch=branch,
                                     review_head=head) != objects):
                raise PermissionError("Reviewed inputs changed")
            epoch = guardian.epoch
            token = guardian.approve(ACTION, scope)
            guardian.require(ACTION, scope=scope, approval=token)
            with guardian.authorized_publication(epoch, ("developer.execute",)):
                with closing(connect()) as db, db:
                    db.execute("PRAGMA foreign_keys=ON")
                    db.execute("BEGIN IMMEDIATE")
                    check()
                    if record_snapshot(db, key) != initial:
                        raise PermissionError("Review record changed during confirmation")
                    if db.execute("SELECT COUNT(*) FROM developer_events").fetchone()[0] >= 10000:
                        raise ValueError("Developer history capacity exceeded")
                    db.execute("INSERT INTO developer_review_refs VALUES (?,?,?,?) "
                               "ON CONFLICT(record_id) DO UPDATE SET workspace=excluded.workspace,"
                               "base_sha=excluded.base_sha,head_sha=excluded.head_sha", (key,workspace,base,head))
                    db.execute("UPDATE developer_records SET state='approved' WHERE id=?", (key,))
                    db.execute("INSERT INTO developer_events VALUES (?,?,?,?)",
                               (str(uuid4()),key,json.dumps({"action":"human-review",**evidence},sort_keys=True),
                                DeveloperStore.now()))
                    check()
            check()
            return {"id":key,"state":"approved",**evidence}


def confirm(scope, evidence, patch):
    if os.getuid() == 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Normal-user interactive terminal required")
    print("NEXUS Developer — revisão histórica, sem autorização de merge ou execução.")
    print(json.dumps({"scope":scope,**evidence}, ensure_ascii=True, sort_keys=True))
    # Preserve every byte visibly without interpreting terminal controls.
    for line in patch.splitlines(keepends=True):
        print(json.dumps(line.decode("latin-1"), ensure_ascii=True))
    return input("Digite YES para registrar a revisão destes commits: ") == "YES"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("record","workspace","branch","base","head","source","receipt"):
        parser.add_argument(name)
    args = parser.parse_args(argv)
    try:
        identity(args.record)
        if (not all(NAME.fullmatch(n) for n in (args.workspace,args.branch,args.source))
                or not args.branch.startswith("review-")
                or not all(OID.fullmatch(n) for n in (args.base,args.head))
                or args.base == args.head or not SHA.fullmatch(args.receipt)):
            raise ValueError("Invalid exact review identity")
        root, guardian = open_managed_controller({ACTION})
        result = review_record(root, guardian, args.record,args.workspace,args.branch,
                               args.base,args.head,args.source,args.receipt,confirm=confirm)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 0
    except (ValueError, OSError, RuntimeError, EOFError, sqlite3.Error, subprocess.SubprocessError) as error:
        print(json.dumps({"state":"operation-unconfirmed","error":str(error)[:1024],
                          "authorization_to_execute":False},ensure_ascii=True),file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
