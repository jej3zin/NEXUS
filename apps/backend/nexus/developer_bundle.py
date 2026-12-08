"""Bounded offline Git bundle import and inspection; no checkout hooks or execution."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time
import zlib

from nexus.developer_access import managed_operation
from nexus.developer_build import MAX_ARTIFACT, compiler_boundary, exact_commit_files
from nexus.developer_import import MAX_FILE, MAX_TOTAL, read_source_archive, _sync_directory
from nexus.developer_patch import NAME, SHA, digest, safe_path
from nexus.developer_release import git, valid
from nexus.developer_human_review import canonical
from nexus.developer_sandbox import _execute_command, workspace_lock
from nexus.developer_task_controller import open_managed_controller
from nexus.developer_workspace import GIT, OID, loose_objects
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write
from nexus.local_update_state import inventory

IMPORT_ACTION = "developer.bundle.import"
INSPECT_ACTION = "developer.bundle.inspect"
MAX_OBJECTS = 256
MAX_EXPANDED = 16 * 1024**2
REF = re.compile(r"refs/heads/[A-Za-z0-9_][A-Za-z0-9_-]{0,63}|refs/tags/[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}")


def bundle_header(data, branch, head):
    if not valid(NAME,branch) or not valid(OID,head) or not isinstance(data,bytes):
        raise ValueError("Invalid bundle identity")
    header, sep, pack = data.partition(b"\n\n")
    if not sep or len(header)>8192 or len(pack)<32 or len(data)>MAX_ARTIFACT:
        raise ValueError("Invalid bundle size or header")
    lines=header.decode("ascii").split("\n")
    if lines[0]!="# v2 git bundle" or not 1<=len(lines)-1<=32:
        raise ValueError("Only standalone SHA-1 bundle v2 supported")
    refs={}
    for line in lines[1:]:
        oid, space, ref=line.partition(" ")
        if not space or not valid(OID,oid) or not valid(REF,ref) or ref in refs:
            raise ValueError("Unsupported bundle ref or prerequisite")
        refs[ref]=oid
    if refs.get("refs/heads/"+branch)!=head:
        raise PermissionError("Selected bundle branch identity mismatch")
    magic,version,count=struct.unpack(">4sII",pack[:12])
    if magic!=b"PACK" or version not in {2,3} or not 1<=count<=MAX_OBJECTS:
        raise ValueError("Invalid or oversized Git pack")
    if hashlib.sha1(pack[:-20],usedforsecurity=False).digest()!=pack[-20:]:
        raise ValueError("Git pack checksum mismatch")
    return refs,count


def read_bundle(path, expected):
    path=Path(path)
    if not path.is_absolute() or not valid(SHA,expected):
        raise ValueError("Absolute bundle path and SHA256 required")
    data, actual=read_source_archive(path)
    if actual!=expected:
        raise PermissionError("Bundle digest mismatch")
    return data


def init_repo(repo, check, *, bare):
    repo.mkdir(mode=0o700)
    git(repo,check,"init","--quiet","--template=","--object-format=sha1",
        "--initial-branch=main",*(("--bare",) if bare else ()))


def unpack_bundle(temp, data, count, head, check):
    source, repo=temp/"input",temp/"unpacked"
    source.mkdir(mode=0o700)
    _write(source,"history.bundle",data)
    init_repo(repo,check,bare=True)
    # Fixed parser in the existing offline, resource-limited transient service.
    # Only the empty private bare repository is writable; no checkout or fetch.
    command=(*compiler_boundary(source,repo),*GIT,"-c","pack.threads=1",
             "-C","/out","bundle","unbundle","/workspace/history.bundle")
    result=_execute_command(command,temp,check,time.monotonic()+60,artifact=True)
    if result["exit_code"]!=0:
        raise ValueError("Bundle parsing failed: "+repr(result["log"][:1024]))
    listing=git(repo,check,"cat-file","--batch-all-objects","--batch-check").decode("ascii").splitlines()
    meta={}
    total=0
    for row in listing:
        parts=row.split(" ")
        if len(parts)!=3:
            raise ValueError("Invalid Git object listing")
        oid,kind,size=parts
        if (not valid(OID,oid) or oid in meta or kind not in {"blob","tree","commit"}
                or not size.isdecimal() or len(size)>8 or int(size)>MAX_FILE):
            raise ValueError("Unsupported Git object")
        total+=int(size)
        if total>MAX_EXPANDED or len(meta)>=MAX_OBJECTS:
            raise ValueError("Expanded Git object budget exceeded")
        meta[oid]=(kind,int(size))
    if len(meta)!=count or meta.get(head,("",0))[0]!="commit":
        raise ValueError("Pack object count or selected commit mismatch")
    git(repo,check,"fsck","--strict","--no-reflogs",head)
    reachable=git(repo,check,"rev-list","--objects","--no-object-names",head).decode("ascii").splitlines()
    if not reachable or len(reachable)!=len(set(reachable)) or not set(reachable)<=set(meta):
        raise ValueError("Invalid reachable history")
    objects={}
    for oid in sorted(reachable):
        kind,size=meta[oid]
        raw=git(repo,check,"cat-file",kind,oid)
        full=kind.encode()+b" "+str(size).encode()+b"\0"+raw
        if len(raw)!=size or hashlib.sha1(full,usedforsecurity=False).hexdigest()!=oid:
            raise ValueError("Git object identity mismatch")
        objects[oid[:2]+"/"+oid[2:]]=zlib.compress(full)
    return objects


def object_body(objects, oid, kind):
    if not valid(OID,oid):
        raise ValueError("Invalid Git object reference")
    try:
        raw=zlib.decompress(objects[oid[:2]+"/"+oid[2:]])
    except (KeyError,zlib.error) as exc:
        raise ValueError("Missing Git object") from exc
    header,sep,body=raw.partition(b"\0")
    if not sep or header!=kind+b" "+str(len(body)).encode():
        raise ValueError("Unexpected Git object kind")
    return body


def commit_info(objects, oid):
    raw=object_body(objects,oid,b"commit")
    headers,sep,message=raw.partition(b"\n\n")
    rows=headers.split(b"\n")
    if not sep or not rows[0].startswith(b"tree "):
        raise ValueError("Invalid commit headers")
    tree=rows[0][5:].decode("ascii")
    parents=[r[7:].decode("ascii") for r in rows[1:] if r.startswith(b"parent ")]
    if not valid(OID,tree) or any(not valid(OID,p) for p in parents) or len(parents)>16:
        raise ValueError("Invalid commit references")
    return {"commit_sha":oid,"tree_sha":tree,"parents":parents,
            "subject":message.split(b"\n",1)[0][:512].decode("utf-8","replace")}


def tree_snapshot(objects, head, check):
    tree=commit_info(objects,head)["tree_sha"]
    files,dirs={},set()
    pending=[(tree,"")]
    total=0
    count=0
    while pending:
        oid,prefix=pending.pop()
        body=object_body(objects,oid,b"tree")
        seen=set()
        while body:
            check()
            count+=1
            if count>256:
                raise ValueError("Git tree exceeds entry budget")
            entry,sep,rest=body.partition(b"\0")
            mode,space,name=entry.partition(b" ")
            if not sep or not space or len(rest)<20:
                raise ValueError("Invalid Git tree entry")
            name=name.decode("ascii")
            path=safe_path(prefix+name)
            if "/" in name or name in seen or name.casefold() in {".gitattributes",".gitmodules"}:
                raise ValueError("Unsupported Git control path")
            seen.add(name)
            child=rest[:20].hex()
            body=rest[20:]
            if mode==b"40000":
                dirs.add(path)
                pending.append((child,path+"/"))
            elif mode==b"100644":
                value=object_body(objects,child,b"blob")
                total+=len(value)
                if len(value)>MAX_FILE or total>MAX_TOTAL:
                    raise ValueError("Checkout exceeds source budget")
                files[path]=value
            else:
                raise ValueError("Only regular non-executable Git files supported")
    if not files:
        raise ValueError("Empty selected checkout")
    exact_commit_files(objects,head,files,check)
    return files,tuple(sorted(dirs)),tree


def materialize(stage, objects, head, files, dirs, tree, check):
    init_repo(stage,check,bare=False)
    for relative,data in objects.items():
        check()
        _write(stage/".git/objects",relative,data)
    git(stage,check,"fsck","--strict","--no-reflogs",head)
    git(stage,check,"update-ref","refs/heads/main",head,"0"*40)
    for path in dirs:
        check()
        (stage/path).mkdir(mode=0o700,parents=True,exist_ok=True)
    for path,data in files.items():
        check()
        _write(stage,path,data)
    # Index only; never checkout or invoke external project filters.
    git(stage,check,"read-tree",head)
    if git(stage,check,"write-tree").strip().decode("ascii")!=tree:
        raise ValueError("Imported index identity mismatch")
    if loose_objects(stage,head,check)!=objects:
        raise ValueError("Imported loose object identity mismatch")


def import_bundle(root,guardian,path,expected,branch,head,target_name,*,confirm):
    if not valid(NAME,target_name) or not valid(NAME,branch) or not valid(OID,head):
        raise ValueError("Invalid bundle import identity")
    root=Path(root)
    with managed_operation(root,guardian,approval_action=IMPORT_ACTION) as check:
        data=read_bundle(path,expected)
        refs,count=bundle_header(data,branch,head)
        workspaces=root/"workspaces"
        workspaces.mkdir(mode=0o700,exist_ok=True)
        _canonical(workspaces,True)
        _sync_directory(root)
        target=workspaces/target_name
        with workspace_lock(workspaces):
            if os.path.lexists(target):
                raise FileExistsError("Workspace already exists")
            with tempfile.TemporaryDirectory(prefix=".developer-bundle-",dir=root.parents[3]) as temporary:
                temp=Path(temporary)
                objects=unpack_bundle(temp,data,count,head,check)
                files,dirs,tree=tree_snapshot(objects,head,check)
                evidence={"version":1,"kind":"git-bundle-import","workspace":target_name,
                          "original_branch":branch,"branch":"main","commit_sha":head,"tree_sha":tree,
                          "bundle_sha256":expected,"advertised_refs":refs,"objects":len(objects),
                          "files":[{"path":p,"bytes":len(v),"sha256":digest(v)} for p,v in sorted(files.items())],
                          "authorization_to_execute":False}
                scope="developer-bundle:"+digest(canonical(evidence))
                check()
                if confirm(scope,evidence) is not True:
                    raise PermissionError("Explicit bundle import confirmation required")
                check()
                if read_bundle(path,expected)!=data:
                    raise PermissionError("Bundle changed during confirmation")
                token=guardian.approve(IMPORT_ACTION,scope)
                guardian.require(IMPORT_ACTION,scope=scope,approval=token)
                check()
                epoch=guardian.epoch
                stage=temp/"workspace"
                materialize(stage,objects,head,files,dirs,tree,check)
                _write(stage/".git","nexus-import.json",canonical(evidence)+b"\n")
                inventory(root.parents[1],prepared=(stage,target.relative_to(root.parents[1]).as_posix()))
                with guardian.authorized_publication(epoch,("developer.execute",)):
                    check()
                    if os.path.lexists(target):
                        raise FileExistsError("Workspace already exists")
                    os.rename(stage,target)
                    _sync_directory(workspaces)
                check()
                return evidence


def inspect_workspace(root,guardian,workspace,head,*,base=None,confirm):
    if not valid(NAME,workspace) or not valid(OID,head) or (base is not None and not valid(OID,base)):
        raise ValueError("Invalid inspection identity")
    root=Path(root)
    with managed_operation(root,guardian,approval_action=INSPECT_ACTION) as check,workspace_lock(root/"workspaces"):
        path=root/"workspaces"/workspace
        objects=loose_objects(path,head,check)
        files,dirs,tree=tree_snapshot(objects,head,check)
        history=[]
        pending=[head]
        seen=set()
        while pending:
            check()
            oid=pending.pop(0)
            if oid in seen:
                continue
            if len(seen)>=MAX_OBJECTS:
                raise ValueError("History exceeds capacity")
            item=commit_info(objects,oid)
            seen.add(oid)
            history.append(item)
            pending.extend(item["parents"])
        if base is not None and base not in seen:
            raise PermissionError("Diff base must be in selected history")
        scope="developer-inspect:"+digest(canonical([workspace,head,base,tree]))
        if confirm(scope,{"workspace":workspace,"head":head,"base":base}) is not True:
            raise PermissionError("Explicit inspection confirmation required")
        check()
        token=guardian.approve(INSPECT_ACTION,scope)
        guardian.require(INSPECT_ACTION,scope=scope,approval=token)
        check()
        result={"workspace":workspace,"branch":"main","commit_sha":head,"tree_sha":tree,
                "history":history,"files":[{"path":p,"sha256":digest(v),"bytes":len(v)}
                                           for p,v in sorted(files.items())],
                "authorization_to_execute":False}
        if base is not None:
            with tempfile.TemporaryDirectory(prefix=".developer-inspect-",dir=root.parents[3]) as temp:
                repo=Path(temp)/"git"
                init_repo(repo,check,bare=True)
                for relative,data in objects.items():
                    check()
                    _write(repo/"objects",relative,data)
                patch=git(repo,check,"diff","--no-ext-diff","--no-textconv","--no-color",
                          "--no-renames","--binary","--full-index",base,head,"--")
                result.update(diff=patch.decode("utf-8","replace"),diff_sha256=digest(patch))
        if loose_objects(path,head,check)!=objects:
            raise PermissionError("Workspace changed during inspection")
        check()
        return result


def confirm(scope,evidence):
    if os.getuid()==0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Normal-user interactive terminal required")
    print("NEXUS Developer — histórico local, sem autorização de execução.")
    print(json.dumps({"scope":scope,"evidence":evidence},ensure_ascii=True,sort_keys=True))
    return input("Digite YES para confirmar: ")=="YES"


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    sub=parser.add_subparsers(dest="operation",required=True)
    imp=sub.add_parser("import",allow_abbrev=False)
    for name in ("path","sha256","branch","head","workspace"):
        imp.add_argument(name)
    view=sub.add_parser("inspect",allow_abbrev=False)
    view.add_argument("workspace");view.add_argument("head");view.add_argument("--base")
    args=parser.parse_args(argv)
    try:
        if not valid(NAME,args.workspace) or not valid(OID,args.head):
            raise ValueError("Invalid workspace or head")
        if args.operation=="import":
            if not Path(args.path).is_absolute() or not valid(SHA,args.sha256) or not valid(NAME,args.branch):
                raise ValueError("Invalid bundle identity")
            root,guardian=open_managed_controller({IMPORT_ACTION})
            result=import_bundle(root,guardian,args.path,args.sha256,args.branch,args.head,args.workspace,confirm=confirm)
        else:
            if args.base is not None and not valid(OID,args.base):
                raise ValueError("Invalid diff base")
            root,guardian=open_managed_controller({INSPECT_ACTION})
            result=inspect_workspace(root,guardian,args.workspace,args.head,base=args.base,confirm=confirm)
        print(json.dumps(result,ensure_ascii=True,sort_keys=True))
        return 0
    except (ValueError,OSError,RuntimeError,EOFError,KeyError,TypeError,subprocess.SubprocessError) as error:
        print(json.dumps({"state":"operation-unconfirmed","error":str(error)[:1024],
                          "authorization_to_execute":False},ensure_ascii=True),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
