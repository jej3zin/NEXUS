"""Human-approved offline distribution of verified build bytes and a tagged Git bundle.

The single published directory is the release receipt. The original workspace,
SQLite draft and running installation are never modified by this controller.
"""
import argparse
from contextlib import closing, ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile

from nexus.developer_access import managed_operation
from nexus.developer_build import MAX_ARTIFACT, verify_build
from nexus.developer_native_build import verify_native
from nexus.developer_arch_package import verify_package
from nexus.developer_human_review import canonical, identity
from nexus.developer_import import _sync_directory
from nexus.developer_patch import NAME, SHA, digest
from nexus.developer_sandbox import workspace_lock
from nexus.developer_task_controller import open_managed_controller
from nexus.developer_workspace import GIT, OID, loose_objects
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write
from nexus.local_update_state import inventory

ACTION = "developer.release.export"
VERIFY_ACTION = "developer.release.verify"
TAG = re.compile(r"v(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})")
KINDS = {"python": ("source.tar", "bytecode.zip"),
         "native": ("source.tar", "program", "package.tar", "build.log")}
ENV = {"PATH":"/usr/bin:/bin","HOME":"/nonexistent","LC_ALL":"C",
       "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_SYSTEM":"/dev/null",
       "GIT_CONFIG_GLOBAL":"/dev/null","GIT_ALLOW_PROTOCOL":"",
       "GIT_NO_LAZY_FETCH":"1","GIT_TERMINAL_PROMPT":"0"}


def valid(pattern, value):
    return isinstance(value,str) and pattern.fullmatch(value) is not None


def release_name(workspace, tag):
    if not valid(NAME,workspace) or not valid(TAG,tag):
        raise ValueError("Invalid release workspace or version")
    return workspace + "--" + tag


def record_snapshot(db, key):
    row = db.execute("SELECT kind,state,title,body FROM developer_records WHERE id=?",(key,)).fetchone()
    if row is None or tuple(row[:2]) != ("release","open"):
        raise PermissionError("Open release record required")
    history = hashlib.sha256()
    for count,event in enumerate(db.execute(
            "SELECT id,event,created_at FROM developer_events WHERE record_id=? ORDER BY rowid LIMIT 10001",
            (key,)),1):
        if count > 10000:
            raise ValueError("Release history capacity exceeded")
        history.update(canonical(tuple(event))+b"\n")
    return tuple(row),history.hexdigest()


def git(repo, check, *args):
    check()
    result = subprocess.run(["/usr/bin/prlimit","--as=1073741824","--cpu=30",
                             "--fsize="+str(MAX_ARTIFACT),"--core=0","--",*GIT,
                             "-C",str(repo),*args],env=ENV,stdin=subprocess.DEVNULL,
                            capture_output=True,check=True,timeout=30,umask=0o077)
    check()
    if len(result.stdout)>1024**2:
        raise ValueError("Git output exceeds capacity")
    return result.stdout


def make_bundle(repo, destination, objects, head, tag, check):
    repo.mkdir(mode=0o700)
    git(repo,check,"init","--quiet","--bare","--template=","--object-format=sha1","--initial-branch=main")
    for relative,raw in sorted(objects.items()):
        check()
        _write(repo/"objects",relative,raw)
    git(repo,check,"fsck","--strict","--no-reflogs",head)
    if git(repo,check,"cat-file","-t",head).strip()!=b"commit":
        raise ValueError("Release head is not a commit")
    git(repo,check,"update-ref","refs/heads/main",head,"0"*40)
    git(repo,check,"update-ref","refs/tags/"+tag,head,"0"*40)
    git(repo,check,"-c","pack.threads=1","bundle","create","--version=2",str(destination),
        "refs/heads/main","refs/tags/"+tag)
    _canonical(destination)
    verify = repo.parent/"verify"
    verify.mkdir(mode=0o700)
    git(verify,check,"init","--quiet","--bare","--template=","--object-format=sha1")
    git(verify,check,"bundle","verify",str(destination))
    refs = git(verify,check,"bundle","list-heads",str(destination)).decode("ascii").splitlines()
    if set(refs)!={head+" refs/heads/main",head+" refs/tags/"+tag} or len(refs)!=2:
        raise ValueError("Unexpected release bundle references")
    git(verify,check,"bundle","unbundle",str(destination))
    git(verify,check,"fsck","--strict","--no-reflogs",head)
    return _read(destination.parent,destination.name,MAX_ARTIFACT)


def build_snapshot(root, kind, build, manifest_sha, workspace, head, arch, arch_sha):
    directory=root/"developer-builds"/build
    manifest=(verify_build if kind=="python" else verify_native)(directory,manifest_sha)
    if (manifest.get("workspace"),manifest.get("commit_sha"))!=(workspace,head):
        raise PermissionError("Build does not match release commit")
    if not valid(OID,manifest.get("tree_sha")):
        raise ValueError("Invalid build tree")
    payload={"build-manifest.json":_read(directory,"manifest.json",1024**2)}
    if digest(payload["build-manifest.json"])!=manifest_sha:
        raise PermissionError("Build manifest changed")
    for name in KINDS[kind]:
        _canonical(directory/name)
        raw=_read(directory,name,MAX_ARTIFACT)
        if manifest["artifacts"][name]!={"bytes":len(raw),"sha256":digest(raw)}:
            raise PermissionError("Build artifact changed")
        payload[name]=raw
    if arch is not None:
        directory=root/"developer-exports"/arch
        package=verify_package(directory,arch_sha)
        if (package.get("workspace"),package.get("commit_sha"),package.get("build"),
                package.get("build_manifest_sha256"),package.get("program"))!=(
                workspace,head,build,manifest_sha,manifest["artifacts"]["program"]):
            raise PermissionError("Arch package does not match build")
        filename=package["filename"]
        raw=_read(directory,filename,MAX_ARTIFACT)
        receipt=_read(directory,"receipt.json",1024**2)
        if package["package"]!={"bytes":len(raw),"sha256":digest(raw)} or digest(receipt)!=arch_sha:
            raise PermissionError("Arch package changed")
        payload[filename]=raw
        payload["arch-receipt.json"]=receipt
    return manifest,payload


def fingerprints(payload):
    return {name:{"bytes":len(raw),"sha256":digest(raw)} for name,raw in sorted(payload.items())}


def checksums(payload):
    return "".join(digest(raw)+"  "+name+"\n" for name,raw in sorted(payload.items())).encode("ascii")


def verify_release(directory, expected):
    directory=Path(directory)
    _canonical(directory,True)
    _canonical(directory/"release.json")
    raw=_read(directory,"release.json",1024**2)
    if not valid(SHA,expected) or digest(raw)!=expected:
        raise PermissionError("Release receipt digest mismatch")
    doc=json.loads(raw)
    if (not isinstance(doc,dict) or doc.get("version")!=1 or doc.get("authorization_to_execute") is not False
            or doc.get("published_remotely") is not False or doc.get("installed") is not False
            or not valid(OID,doc.get("commit_sha")) or not valid(OID,doc.get("tree_sha"))
            or doc.get("build_kind") not in KINDS or not valid(TAG,doc.get("tag"))
            or not valid(NAME,doc.get("workspace")) or not isinstance(doc.get("files"),dict)):
        raise ValueError("Invalid release receipt")
    identity(doc["record_id"])
    names={"build-manifest.json","history.bundle","RELEASE-NOTES.md","SHA256SUMS",*KINDS[doc["build_kind"]]}
    if doc.get("arch_receipt_sha256") is not None:
        if doc["build_kind"]!="native" or not valid(SHA,doc["arch_receipt_sha256"]):
            raise ValueError("Invalid release Arch receipt")
        from nexus.developer_arch_package import package_identity
        names.update({"arch-receipt.json",package_identity(doc["workspace"],doc["commit_sha"])[2]})
    if set(doc["files"])!=names or {p.name for p in directory.iterdir()}!=names|{"release.json"}:
        raise ValueError("Unexpected release files")
    payload={}
    for name in names:
        _canonical(directory/name)
        if (directory/name).stat().st_mode & 0o111:
            raise ValueError("Release artifact must be inert")
        payload[name]=_read(directory,name,MAX_ARTIFACT)
    if (fingerprints(payload)!=doc["files"]
            or payload["SHA256SUMS"]!=checksums({k:v for k,v in payload.items() if k!="SHA256SUMS"})
            or digest(payload["build-manifest.json"])!=doc.get("build_manifest_sha256")):
        raise ValueError("Release artifact integrity mismatch")
    build_doc=json.loads(payload["build-manifest.json"])
    if (build_doc.get("workspace"),build_doc.get("commit_sha"),build_doc.get("tree_sha"))!=(
            doc["workspace"],doc["commit_sha"],doc["tree_sha"]):
        raise ValueError("Release build identity mismatch")
    if build_doc.get("artifacts")!=fingerprints({n:payload[n] for n in KINDS[doc["build_kind"]]}):
        raise ValueError("Release build artifact mismatch")
    if doc.get("arch_receipt_sha256") is not None:
        arch_raw=payload["arch-receipt.json"]
        if digest(arch_raw)!=doc["arch_receipt_sha256"]:
            raise ValueError("Release Arch receipt mismatch")
        arch_doc=json.loads(arch_raw)
        from nexus.developer_arch_package import package_identity
        filename=package_identity(doc["workspace"],doc["commit_sha"])[2]
        if (arch_doc.get("workspace"),arch_doc.get("commit_sha"),arch_doc.get("build_manifest_sha256"),
                arch_doc.get("filename"),arch_doc.get("package"))!=(
                doc["workspace"],doc["commit_sha"],doc["build_manifest_sha256"],filename,
                fingerprints({filename:payload[filename]})[filename]):
            raise ValueError("Release Arch artifact mismatch")
    header,sep,_=payload["history.bundle"].partition(b"\n\n")
    expected_refs={doc["commit_sha"]+" refs/heads/main",doc["commit_sha"]+" refs/tags/"+doc["tag"]}
    lines=header.decode("ascii").splitlines()
    if not sep or len(lines)!=3 or lines[0]!="# v2 git bundle" or set(lines[1:])!=expected_refs:
        raise ValueError("Release bundle identity mismatch")
    return doc


def export_release(root,guardian,key,workspace,head,tag,kind,build,manifest_sha,*,arch=None,arch_sha=None,confirm):
    identity(key)
    name=release_name(workspace,tag)
    if (kind not in KINDS or not valid(NAME,build) or not valid(OID,head) or not valid(SHA,manifest_sha)
            or (arch is None)!=(arch_sha is None)
            or (arch is not None and (kind!="native" or not valid(NAME,arch) or not valid(SHA,arch_sha)))):
        raise ValueError("Invalid release build identity")
    root=Path(root)
    def connect():
        return sqlite3.connect((root/"nexus.db").as_uri()+"?mode=rw",uri=True,timeout=0.15)
    registry=root/"developer-releases"
    target=registry/name
    with managed_operation(root,guardian,approval_action=ACTION) as check, ExitStack() as locks:
        locks.enter_context(workspace_lock(root/"workspaces"))
        locks.enter_context(workspace_lock(root/"developer-builds"))
        if arch is not None:
            locks.enter_context(workspace_lock(root/"developer-exports"))
        if os.path.lexists(target):
            raise FileExistsError("Release version already exists")
        with closing(connect()) as db:
            db.execute("BEGIN")
            initial=record_snapshot(db,key)
        objects=loose_objects(root/"workspaces"/workspace,head,check)
        manifest,payload=build_snapshot(root,kind,build,manifest_sha,workspace,head,arch,arch_sha)
        import zlib
        commit=zlib.decompress(objects[head[:2]+"/"+head[2:]]).partition(b"\0")[2]
        if commit.split(b"\n",1)[0]!=b"tree "+manifest["tree_sha"].encode("ascii"):
            raise PermissionError("Build tree does not match commit")
        with tempfile.TemporaryDirectory(prefix=".developer-release-",dir=root.parents[3]) as temp:
            temp=Path(temp)
            stage=temp/"release"
            stage.mkdir(mode=0o700)
            payload["history.bundle"]=make_bundle(temp/"git",temp/"history.bundle",objects,head,tag,check)
            payload["RELEASE-NOTES.md"]=(f"# {initial[0][2]} — {tag}\n\n"
                                        f"Commit: {head}\n\n{initial[0][3]}\n").encode("utf-8")
            payload["SHA256SUMS"]=checksums(payload)
            doc={"version":1,"record_id":key,"record_sha256":digest(canonical(initial)),
                 "workspace":workspace,"commit_sha":head,"tree_sha":manifest["tree_sha"],
                 "tag":tag,"build_kind":kind,"build":build,"build_manifest_sha256":manifest_sha,
                 "arch_receipt_sha256":arch_sha,"files":fingerprints(payload),
                 "published_remotely":False,"installed":False,"authorization_to_execute":False}
            receipt=canonical(doc)+b"\n"
            receipt_sha=digest(receipt)
            for filename,raw in payload.items():
                check()
                _write(stage,filename,raw)
            _write(stage,"release.json",receipt)
            verify_release(stage,receipt_sha)
            scope="developer-release:"+receipt_sha
            check()
            if confirm(scope,doc,initial[0][2],initial[0][3]) is not True:
                raise PermissionError("Explicit release confirmation required")
            check()
            # Compare original artifact snapshot, excluding generated files.
            current_manifest,current_payload=build_snapshot(root,kind,build,manifest_sha,workspace,head,arch,arch_sha)
            if (current_manifest!=manifest or any(payload[k]!=v for k,v in current_payload.items())
                    or loose_objects(root/"workspaces"/workspace,head,check)!=objects):
                raise PermissionError("Release inputs changed")
            verify_release(stage,receipt_sha)
            epoch=guardian.epoch
            token=guardian.approve(ACTION,scope)
            guardian.require(ACTION,scope=scope,approval=token)
            check()
            registry.mkdir(mode=0o700,exist_ok=True)
            _canonical(registry,True)
            _sync_directory(root)
            with workspace_lock(registry):
                inventory(root.parents[1],prepared=(stage,target.relative_to(root.parents[1]).as_posix()))
                with guardian.authorized_publication(epoch,("developer.execute",)):
                    with closing(connect()) as db,db:
                        db.execute("BEGIN IMMEDIATE")
                        check()
                        if record_snapshot(db,key)!=initial:
                            raise PermissionError("Release record changed during confirmation")
                        if os.path.lexists(target):
                            raise FileExistsError("Release version already exists")
                        os.rename(stage,target)
                        _sync_directory(registry)
                check()
            return {**doc,"release":name,"receipt_sha256":receipt_sha}


def confirm(scope,doc,title,body):
    if os.getuid()==0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Normal-user interactive terminal required")
    print("NEXUS Developer — exportação offline, sem instalação ou publicação remota.")
    print(json.dumps({"scope":scope,"receipt":doc,"title":title,"notes":body},ensure_ascii=True,sort_keys=True))
    return input("Digite YES para autorizar a release: ")=="YES"


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    sub=parser.add_subparsers(dest="operation",required=True)
    exp=sub.add_parser("export",allow_abbrev=False)
    for name in ("record","workspace","head","tag","kind","build","manifest"):
        exp.add_argument(name)
    exp.add_argument("--arch");exp.add_argument("--arch-sha")
    ver=sub.add_parser("verify",allow_abbrev=False)
    for name in ("workspace","tag","receipt"):
        ver.add_argument(name)
    args=parser.parse_args(argv)
    try:
        name=release_name(args.workspace,args.tag)
        if args.operation=="export":
            identity(args.record)
            if (not valid(OID,args.head) or args.kind not in KINDS or not valid(NAME,args.build)
                    or not valid(SHA,args.manifest) or (args.arch is None)!=(args.arch_sha is None)
                    or (args.arch is not None and (args.kind!="native" or not valid(NAME,args.arch) or not valid(SHA,args.arch_sha)))):
                raise ValueError("Invalid release identity")
            root,guardian=open_managed_controller({ACTION})
            result=export_release(root,guardian,args.record,args.workspace,args.head,args.tag,
                                  args.kind,args.build,args.manifest,arch=args.arch,arch_sha=args.arch_sha,confirm=confirm)
        else:
            if not valid(SHA,args.receipt):
                raise ValueError("Expected independent release receipt digest")
            root,guardian=open_managed_controller({VERIFY_ACTION})
            with managed_operation(root,guardian,approval_action=VERIFY_ACTION) as check:
                scope="developer-release-verify:"+name+":"+args.receipt
                if confirm(scope,{},"Verify release","Read only") is not True:
                    raise PermissionError("Explicit verification required")
                check()
                token=guardian.approve(VERIFY_ACTION,scope)
                guardian.require(VERIFY_ACTION,scope=scope,approval=token)
                check()
                result=verify_release(root/"developer-releases"/name,args.receipt)
                if (result["workspace"],result["tag"])!=(args.workspace,args.tag):
                    raise PermissionError("Release identity mismatch")
                check()
        print(json.dumps(result,ensure_ascii=True,sort_keys=True))
        return 0
    except (ValueError,OSError,RuntimeError,EOFError,KeyError,TypeError,sqlite3.Error,subprocess.SubprocessError) as error:
        print(json.dumps({"state":"operation-unconfirmed","error":str(error)[:1024],
                          "authorization_to_execute":False},ensure_ascii=True),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
