"""Explicit anonymous GitHub reads; remote metadata never grants local authority."""
import argparse
import asyncio
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

import httpx
from nexus.developer import DeveloperStore
from nexus.developer_access import managed_operation
from nexus.guardian import Decision
from nexus.developer_human_review import canonical, identity
from nexus.developer_patch import digest
from nexus.developer_task_controller import open_managed_controller
from nexus.integration_transport import ExternalTransport

ORIGIN = "https://api.github.com"
NETWORK = "network.external"
IMPORT = "developer.github.import"
EXPORT = "developer.github.export"
NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}"
KINDS = {"issue":"issues","review":"pulls","release":"releases"}
RECORD = re.compile(r"("+NAME+r")/("+NAME+r"):(issue|review|release):([1-9][0-9]{0,14})")
CHECKS = re.compile(r"("+NAME+r")/("+NAME+r"):(checks):([0-9a-f]{40})")


def reference(value):
    if not isinstance(value,str):
        raise ValueError("Invalid GitHub reference")
    match = RECORD.fullmatch(value) or CHECKS.fullmatch(value)
    if match is None:
        raise ValueError("Expected owner/repo:issue|review|release:number or owner/repo:checks:commit")
    owner, repo, kind, number = match.groups()
    if repo.endswith("."):
        raise ValueError("Invalid repository name")
    return owner.lower(),repo.lower(),kind,number


def endpoint_for(value):
    owner,repo,kind,number=reference(value)
    path=f"commits/{number}/check-runs" if kind=="checks" else f"{KINDS[kind]}/{number}"
    return f"{ORIGIN}/repos/{owner}/{repo}/{path}"


def text(value, maximum, *, required=False):
    if (not isinstance(value,str) or len(value)>maximum or (required and not value.strip())
            or any(ord(c)<32 and c not in "\n\r\t" or ord(c)==127 for c in value)):
        raise ValueError("Invalid remote text")
    # Lone surrogate escapes in remote JSON must not reach SQLite or terminal.
    value.encode("utf-8")
    return value


def normalize(value,payload):
    owner,repo,kind,number=reference(value)
    endpoint=endpoint_for(value)
    if not isinstance(payload,dict):
        raise ValueError("Invalid GitHub response")
    if kind=="checks":
        runs=payload.get("check_runs")
        total=payload.get("total_count")
        if (type(total) is not int or total<0 or not isinstance(runs,list)
                or len(runs)>30 or len(runs)>total):
            raise ValueError("Invalid check runs response")
        seen=set()
        checks=[]
        for run in runs:
            if not isinstance(run,dict) or run.get("head_sha")!=number:
                raise ValueError("Check run commit identity mismatch")
            key=run.get("id")
            if type(key) is not int or key<=0 or key in seen:
                raise ValueError("Invalid check run identity")
            seen.add(key)
            if run.get("url")!=f"{ORIGIN}/repos/{owner}/{repo}/check-runs/{key}":
                # GitHub may preserve repository casing.
                url=run.get("url")
                if not isinstance(url,str) or url.lower()!=f"{ORIGIN}/repos/{owner}/{repo}/check-runs/{key}":
                    raise ValueError("Check run repository identity mismatch")
            checks.append({"id":key,"name":text(run.get("name"),200,required=True),
                           "status":text(run.get("status"),40,required=True),
                           "conclusion":None if run.get("conclusion") is None else text(run["conclusion"],40)})
        return {"source":f"github:{owner}/{repo}:checks:{number}","commit_sha":number,
                "total_count":total,"checks":checks,"complete":len(checks)==total,
                "authorization_to_execute":False,"verified_local_tests":False}
    url=payload.get("url")
    remote_number=payload.get("id" if kind=="release" else "number")
    if (not isinstance(url,str) or url.lower()!=endpoint or type(remote_number) is not int
            or remote_number!=int(number) or (kind=="issue" and "pull_request" in payload)):
        raise ValueError("GitHub record identity mismatch")
    title=payload.get("name") or payload.get("tag_name") if kind=="release" else payload.get("title")
    title=text(title,200,required=True)
    body=text("" if payload.get("body") is None else payload["body"],15000)
    record={"source":f"github:{owner}/{repo}:{kind}:{number}","kind":kind,"title":title,
            "body":f"External snapshot (untrusted; imported as draft)\nSource: {endpoint}\n\n{body}"}
    return {**record,"sha256":digest(canonical(record))}


async def fetch(value,guardian,check,confirm):
    endpoint=endpoint_for(value)
    def network_check():
        check()
        with guardian.lock:
            if guardian.policy.evaluate(NETWORK) != Decision.APPROVAL_REQUIRED:
                raise PermissionError("GitHub network approval policy changed")
    network_check()
    if confirm("Consulta HTTPS anônima; somente GET",{"endpoint":endpoint}) is not True:
        raise PermissionError("Explicit network confirmation required")
    network_check()
    approval=guardian.approve(NETWORK,endpoint)
    task=asyncio.create_task(ExternalTransport(endpoint).request(guardian,approval))
    try:
        while True:
            network_check()
            done,_=await asyncio.wait({task},timeout=0.1)
            if done:
                network_check()
                result=normalize(value,task.result())
                network_check()
                return result
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task,return_exceptions=True)


def operate(root,guardian,value,*,online=False,import_draft=False,confirm):
    # No ambient online preference, stored credential, automatic retries or agent tool.
    if online is not True:
        raise PermissionError("Explicit --online required")
    _,_,kind,_=reference(value)
    if import_draft and kind=="checks":
        raise ValueError("Check observations cannot be imported as approvals")
    root=Path(root)
    with managed_operation(root,guardian,approval_action=IMPORT if import_draft else None) as check:
        record=asyncio.run(fetch(value,guardian,check,confirm))
        check()
        if not import_draft:
            return {**record,"authorization_to_execute":False}
        scope="developer-github-import:"+record["sha256"]
        if confirm("Importar rascunho local; sem aprovação ou execução",{"scope":scope,"record":record}) is not True:
            raise PermissionError("Explicit draft confirmation required")
        check()
        epoch=guardian.epoch
        token=guardian.approve(IMPORT,scope)
        guardian.require(IMPORT,scope=scope,approval=token)
        check()
        with guardian.authorized_publication(epoch,("developer.execute",)):
            with closing(sqlite3.connect((root/"nexus.db").as_uri()+"?mode=rw",uri=True,timeout=0.15)) as db,db:
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("BEGIN IMMEDIATE")
                check()
                result=DeveloperStore.import_external_in(db,record,strict_snapshot=True)
                check()
        check()
        return {**result,"source":record["source"],"sha256":record["sha256"],"authorization_to_execute":False}


def export_local(root,guardian,key,confirm):
    identity(key)
    root=Path(root)
    def snapshot():
        with closing(sqlite3.connect((root/"nexus.db").as_uri()+"?mode=ro",uri=True,timeout=0.15)) as db:
            db.execute("BEGIN")
            row=db.execute("SELECT kind,title,body,state FROM developer_records WHERE id=?",(key,)).fetchone()
            if row is None:
                raise ValueError("Unknown record")
            return {"id":key,"kind":row[0],"title":row[1],"body":row[2],"local_state":row[3]}
    with managed_operation(root,guardian,approval_action=EXPORT) as check:
        record=snapshot()
        scope="developer-github-export:"+digest(canonical(record))
        if confirm("Exportar metadados ao terminal; nenhuma conexão externa",{"scope":scope,"record":record}) is not True:
            raise PermissionError("Explicit export confirmation required")
        check()
        token=guardian.approve(EXPORT,scope)
        guardian.require(EXPORT,scope=scope,approval=token)
        check()
        if snapshot()!=record:
            raise PermissionError("Local record changed")
        check()
        return {"record":record,"sha256":digest(canonical(record)),"published_remotely":False,
                "authorization_to_execute":False}


def confirm(title,document):
    print(title)
    print(json.dumps(document,ensure_ascii=True,sort_keys=True,indent=2))
    return input("Digite YES para confirmar: ")=="YES"


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    sub=parser.add_subparsers(dest="operation",required=True)
    for operation in ("inspect","import"):
        cmd=sub.add_parser(operation,allow_abbrev=False)
        cmd.add_argument("reference")
        cmd.add_argument("--online",action="store_true")
    exp=sub.add_parser("export",allow_abbrev=False)
    exp.add_argument("record")
    args=parser.parse_args(argv)
    try:
        if args.operation=="export":
            identity(args.record)
            root,guardian=open_managed_controller({EXPORT})
            result=export_local(root,guardian,args.record,confirm)
        else:
            if not args.online:
                raise PermissionError("Explicit --online required")
            _,_,kind,_=reference(args.reference)
            if args.operation=="import" and kind=="checks":
                raise ValueError("Checks are observations only")
            root,guardian=open_managed_controller({NETWORK,IMPORT} if args.operation=="import" else {NETWORK})
            result=operate(root,guardian,args.reference,online=True,import_draft=args.operation=="import",confirm=confirm)
        print(json.dumps(result,ensure_ascii=True,sort_keys=True))
        return 0
    except (ValueError,OSError,RuntimeError,EOFError,sqlite3.Error,httpx.HTTPError) as error:
        print(json.dumps({"state":"operation-unconfirmed","error":str(error)[:512],
                          "authorization_to_execute":False},ensure_ascii=True),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
