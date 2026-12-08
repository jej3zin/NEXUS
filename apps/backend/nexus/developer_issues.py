"""Issue metadata journal and human-only verified Git linkage/closure.

The existing developer_events journal is the persistence format. No schema
migration, mutable checkout, or execution authority is introduced.
"""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4
import zlib

from nexus.developer import DeveloperStore
from nexus.developer_access import managed_operation
from nexus.developer_human_review import canonical, identity
from nexus.developer_patch import NAME, digest
from nexus.developer_sandbox import workspace_lock
from nexus.developer_task_controller import open_managed_controller
from nexus.developer_workspace import OID, loose_objects

PRIORITIES = ("low", "normal", "high", "critical")
LINK_ACTION = "developer.issue.link"
CLOSE_ACTION = "developer.issue.close"
MAX_LINKS = 30
MAX_EVENTS = 10000


def issue_snapshot(db, key):
    row = db.execute("SELECT kind,state,title,body FROM developer_records WHERE id=?", (key,)).fetchone()
    if row is None or row[0] != "issue":
        raise ValueError("Unknown issue")
    history = hashlib.sha256()
    priority, links = "normal", []
    for count, event in enumerate(db.execute(
            "SELECT id,event,created_at FROM developer_events WHERE record_id=? ORDER BY rowid LIMIT 10001",
            (key,)), 1):
        if count > MAX_EVENTS:
            raise ValueError("Issue history capacity exceeded")
        history.update(canonical(tuple(event)) + b"\n")
        try:
            value = json.loads(event[1])
        except (ValueError, TypeError):
            continue  # Legacy plain-text event, e.g. created.
        if not isinstance(value, dict):
            continue
        if value.get("action") == "issue-priority":
            p = value.get("priority")
            if p not in PRIORITIES:
                raise ValueError("Invalid issue priority event")
            priority = p
        elif value.get("action") == "issue-link":
            workspace, head = value.get("workspace"), value.get("commit_sha")
            if (not isinstance(workspace, str) or not NAME.fullmatch(workspace)
                    or not isinstance(head, str) or not OID.fullmatch(head)
                    or value.get("authorization_to_execute") is not False):
                raise ValueError("Invalid issue link event")
            link = {"workspace": workspace, "commit_sha": head}
            if link not in links:
                links.append(link)
            if len(links) > MAX_LINKS:
                raise ValueError("Issue link capacity exceeded")
    return tuple(row), history.hexdigest(), priority, links


def issue_metadata(db, key):
    _, revision, priority, links = issue_snapshot(db, key)
    return {"priority": priority, "revision": revision, "commit_links": links}


def append_event(db, key, event):
    if db.execute("SELECT COUNT(*) FROM developer_events").fetchone()[0] >= MAX_EVENTS:
        raise ValueError("Developer event capacity reached")
    db.execute("INSERT INTO developer_events VALUES (?,?,?,?)",
               (str(uuid4()), key, json.dumps(event, ensure_ascii=True, sort_keys=True), DeveloperStore.now()))


def set_priority(db, key, priority, expected_revision):
    if priority not in PRIORITIES:
        raise ValueError("Invalid priority")
    row, revision, old, _ = issue_snapshot(db, key)
    if row[1] not in {"draft", "open"} or revision != expected_revision:
        raise ValueError("Issue state or history changed")
    if priority != old:
        append_event(db, key, {"action":"issue-priority", "before":old, "priority":priority,
                               "authorization_to_execute":False})
    return {"id":key, "state":row[1], **issue_metadata(db, key), "authorization_to_execute":False}


def commit_objects(root, workspace, head, check):
    objects = loose_objects(root/"workspaces"/workspace, head, check)
    raw = zlib.decompress(objects[head[:2]+"/"+head[2:]])
    if not raw.startswith(b"commit "):
        raise ValueError("Expected exact main commit")
    return objects


def human_operation(root, guardian, key, operation, *, workspace=None, head=None, reason=None, confirm):
    identity(key)
    if operation == "link":
        if (not isinstance(workspace,str) or not NAME.fullmatch(workspace)
                or not isinstance(head,str) or not OID.fullmatch(head) or reason is not None):
            raise ValueError("Expected exact workspace and commit")
        action = LINK_ACTION
    elif operation == "close":
        if workspace is not None or head is not None or not isinstance(reason,str) or not reason.strip() or len(reason)>2000:
            raise ValueError("Explicit closure reason required")
        action = CLOSE_ACTION
    else:
        raise ValueError("Unsupported issue operation")
    root = Path(root)
    def connect():
        return sqlite3.connect((root/"nexus.db").as_uri()+"?mode=rw", uri=True, timeout=0.15)
    from contextlib import nullcontext
    with managed_operation(root, guardian, approval_action=action) as check, (workspace_lock(root/"workspaces") if operation=="link" else nullcontext()):
        with closing(connect()) as db:
            db.execute("BEGIN")
            initial = issue_snapshot(db,key)
        if initial[0][1] != "open":
            raise PermissionError("Open issue required")
        evidence = {"version":1,"record_id":key,"record_sha256":digest(canonical(initial)),
                    "action":"issue-"+operation,"authorization_to_execute":False}
        if operation=="link":
            if {"workspace":workspace,"commit_sha":head} in initial[3]:
                raise ValueError("Commit already linked")
            if len(initial[3]) >= MAX_LINKS:
                raise ValueError("Issue link capacity reached")
            objects = commit_objects(root,workspace,head,check)
            evidence.update(workspace=workspace,commit_sha=head)
        else:
            evidence.update(reason=reason)
        scope = "developer-issue:" + digest(canonical(evidence))
        check()
        if confirm(scope, evidence, {"title":initial[0][2],"body":initial[0][3],
                                     "priority":initial[2],"commit_links":initial[3]}) is not True:
            raise PermissionError("Explicit issue confirmation required")
        check()
        if operation=="link" and commit_objects(root,workspace,head,check)!=objects:
            raise PermissionError("Commit objects changed")
        epoch = guardian.epoch
        token = guardian.approve(action,scope)
        guardian.require(action,scope=scope,approval=token)
        check()
        with guardian.authorized_publication(epoch,("developer.execute",)):
            with closing(connect()) as db, db:
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("BEGIN IMMEDIATE")
                check()
                if issue_snapshot(db,key)!=initial:
                    raise PermissionError("Issue changed during confirmation")
                if operation=="close":
                    db.execute("UPDATE developer_records SET state='closed' WHERE id=?",(key,))
                append_event(db,key,evidence)
                result = {"id":key,"state":"closed" if operation=="close" else "open",
                          **issue_metadata(db,key),"authorization_to_execute":False}
                check()
        check()
        return result


def confirm(scope, evidence, issue):
    if os.getuid()==0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Normal-user interactive terminal required")
    print("NEXUS Developer — metadados de issue; sem execução ou merge.")
    print(json.dumps({"scope":scope,"evidence":evidence,"issue":issue},ensure_ascii=True,sort_keys=True))
    return input("Digite YES para confirmar esta alteração: ")=="YES"


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    commands=parser.add_subparsers(dest="operation",required=True)
    link=commands.add_parser("link",allow_abbrev=False)
    link.add_argument("record");link.add_argument("workspace");link.add_argument("head")
    close=commands.add_parser("close",allow_abbrev=False)
    close.add_argument("record");close.add_argument("reason")
    args=parser.parse_args(argv)
    try:
        identity(args.record)
        if args.operation=="link":
            if not NAME.fullmatch(args.workspace) or not OID.fullmatch(args.head):
                raise ValueError("Invalid commit identity")
            kwargs={"workspace":args.workspace,"head":args.head}
            action=LINK_ACTION
        else:
            if not args.reason.strip() or len(args.reason)>2000:
                raise ValueError("Explicit closure reason required")
            kwargs={"reason":args.reason}
            action=CLOSE_ACTION
        root,guardian=open_managed_controller({action})
        result=human_operation(root,guardian,args.record,args.operation,confirm=confirm,**kwargs)
        print(json.dumps(result,ensure_ascii=True,sort_keys=True))
        return 0
    except (ValueError,OSError,RuntimeError,EOFError,sqlite3.Error) as error:
        print(json.dumps({"state":"operation-unconfirmed","error":str(error)[:1024],
                          "authorization_to_execute":False},ensure_ascii=True),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
