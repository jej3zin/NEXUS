"""Git bundle import with real objects, restricted tree and native parser gate."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess

import pytest

from nexus import developer_bundle as bundle
from nexus.developer_patch import digest
from nexus.developer_release import ENV
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_workspace import git


def make_bundle(tmp_path, *, unsafe=None):
    origin=tmp_path/"origin"
    origin.mkdir(mode=0o700)
    git(origin,"init","--quiet","--template=","--object-format=sha1","--initial-branch=main")
    def commit(message):
        git(origin,"add","--all")
        git(origin,"-c","user.name=Fixture","-c","user.email=fixture@localhost","commit","--quiet","-m",message)
        return git(origin,"rev-parse","HEAD").strip().decode()
    (origin/"main.py").write_bytes(b"print('before')\n")
    base=commit("Initial")
    (origin/"main.py").write_bytes(b"print('after')\n")
    (origin/"data.bin").write_bytes(b"\x00\xff")
    if unsafe=="symlink":
        (origin/"link").symlink_to("/etc/passwd")
    elif unsafe=="executable":
        (origin/"main.py").chmod(0o700)
    elif unsafe=="attributes":
        (origin/".gitattributes").write_text("*.py filter=external\n")
    head=commit("Second")
    git(origin,"tag","v1.0.0")
    path=tmp_path/"history.bundle"
    git(origin,"bundle","create","--version=2",str(path),"refs/heads/main","refs/tags/v1.0.0")
    return origin,path,base,head,digest(path.read_bytes())


@pytest.fixture
def input_bundle(tmp_path):
    return make_bundle(tmp_path)


@pytest.fixture
def parser(monkeypatch):
    """Real Git on harmless fixtures only, not a native isolation claim."""
    calls=[]
    def execute(command,temp,check,deadline,*,artifact=False):
        check()
        assert artifact and "--unshare-all" in command and "--clearenv" in command
        assert command[-3:]==("bundle","unbundle","/workspace/history.bundle")
        source=command[command.index("/workspace")-1]
        output=command[command.index("/out")-1]
        args=command[command.index("--")+1:]
        args=[output if a=="/out" else source+a[len("/workspace"):] if a.startswith("/workspace/") else a for a in args]
        calls.append(args)
        result=subprocess.run(args,env=ENV,capture_output=True,text=True,timeout=30,umask=0o077)
        check()
        return {"exit_code":result.returncode,"log":result.stdout+result.stderr}
    monkeypatch.setattr(bundle,"_execute_command",execute)
    return calls


@pytest.fixture
def controller(profile):
    root,manager,owner,_=profile
    guardian=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({bundle.IMPORT_ACTION,bundle.INSPECT_ACTION})))
    return root,owner,guardian


def invoke(controller,input_bundle,*,confirm=lambda *a:True,**overrides):
    root,_,guardian=controller
    _,path,_,head,sha=input_bundle
    args=dict(path=path,expected=sha,branch="main",head=head,target_name="imported")
    args.update(overrides)
    return bundle.import_bundle(root,guardian,**args,confirm=confirm)


def test_import_preserves_exact_history_and_inspection(controller,input_bundle,parser):
    root,_,guardian=controller
    origin,path,base,head,sha=input_bundle
    seen=[]
    result=invoke(controller,input_bundle,confirm=lambda *args:seen.append(args) or True)
    dest=root/"workspaces/imported"
    assert result["commit_sha"]==head and result["bundle_sha256"]==sha
    assert seen[0][0]=="developer-bundle:"+digest(bundle.canonical(result))
    assert len(parser)==1
    assert git(dest,"rev-parse","HEAD").strip().decode()==head
    assert git(dest,"rev-parse","HEAD^").strip().decode()==base
    assert git(dest,"show","HEAD^:main.py")==b"print('before')\n"
    assert (dest/"main.py").read_bytes()==b"print('after')\n"
    assert (dest/"data.bin").read_bytes()==b"\x00\xff"
    assert git(dest,"status","--porcelain","--untracked-files=all")==b""
    assert git(dest,"remote")==b"" and git(dest,"tag","--list")==b""
    assert not (dest/"main.py").stat().st_mode & 0o111
    assert result["authorization_to_execute"] is False
    inspected=bundle.inspect_workspace(root,guardian,"imported",head,base=base,confirm=lambda *a:True)
    assert [item["commit_sha"] for item in inspected["history"]]==[head,base]
    assert "-print('before')" in inspected["diff"] and "+print('after')" in inspected["diff"]
    assert inspected["diff_sha256"]==digest(inspected["diff"].encode())
    assert inspected["authorization_to_execute"] is False and not guardian.approvals
    assert git(origin,"rev-parse","HEAD").strip().decode()==head
    with pytest.raises(FileExistsError):
        invoke(controller,input_bundle,confirm=lambda *a:pytest.fail("duplicate import"))


@pytest.mark.parametrize("field,value",[("expected","f"*64),("branch","other"),("head","f"*40)])
def test_bad_identity_never_parses(controller,input_bundle,parser,field,value):
    with pytest.raises(PermissionError):
        invoke(controller,input_bundle,**{field:value},confirm=lambda *a:pytest.fail("invalid identity"))
    assert not parser


@pytest.mark.parametrize("kind",["prerequisite","version","pack-count","pack-checksum"])
def test_bad_header_never_parses(controller,input_bundle,parser,kind):
    _,path,_,head,_=input_bundle
    header,_,pack=path.read_bytes().partition(b"\n\n")
    if kind=="prerequisite":
        header+=b"\n-"+b"a"*40+b" prerequisite"
    elif kind=="version":
        header=header.replace(b"# v2",b"# v3")
    elif kind=="pack-count":
        pack=pack[:8]+struct.pack(">I",257)+pack[12:-20]
        pack+=hashlib.sha1(pack,usedforsecurity=False).digest()
    else:
        pack=pack[:-1]+bytes([pack[-1]^1])
    raw=header+b"\n\n"+pack
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        invoke(controller,input_bundle,expected=digest(raw),confirm=lambda *a:pytest.fail("bad bundle"))
    assert not parser


@pytest.mark.parametrize("unsafe",["symlink","executable","attributes"])
def test_unsafe_selected_tree_never_publishes(controller,tmp_path,parser,unsafe):
    source=make_bundle(tmp_path,unsafe=unsafe)
    with pytest.raises(ValueError):
        invoke(controller,source,confirm=lambda *a:pytest.fail("unsafe checkout"))
    assert not (controller[0]/"workspaces/imported").exists()


def test_refusal_and_revocation(controller,input_bundle,parser):
    with pytest.raises(PermissionError,match="confirmation"):
        invoke(controller,input_bundle,confirm=lambda *a:False)
    def revoke(*args):
        controller[1].set_stopped(True)
        controller[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        invoke(controller,input_bundle,confirm=revoke)
    assert not (controller[0]/"workspaces/imported").exists()
    assert not list(controller[0].parents[3].glob(".developer-bundle-*"))


def test_changed_bundle_during_confirmation(controller,input_bundle,parser):
    def change(*args):
        input_bundle[1].write_bytes(b"tampered")
        return True
    with pytest.raises(PermissionError):
        invoke(controller,input_bundle,confirm=change)
    assert not (controller[0]/"workspaces/imported").exists()


def test_import_recovered_with_exact_history(controller,input_bundle,parser):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory,prepare_state
    result=invoke(controller,input_bundle)
    root=controller[0]
    state,manager=root.parents[1],root.parents[3]
    candidate=Candidate(state.name,"b"*40)
    (manager/"releases"/candidate.head_sha).mkdir(mode=0o700)
    files,dirs=inventory(state)
    restored=prepare_state(manager,candidate,config_paths=tuple(sorted(files)))["state"]
    dest=restored/"nexus/foundation/workspaces/imported"
    assert git(dest,"rev-parse","HEAD").strip().decode()==result["commit_sha"]
    assert git(dest,"rev-parse","HEAD^").strip().decode()==input_bundle[2]
    assert inventory(restored)==(files,dirs)


def test_inspect_rejects_stale_base_and_revocation(controller,input_bundle,parser):
    root,owner,guardian=controller
    result=invoke(controller,input_bundle)
    head=result["commit_sha"]
    with pytest.raises(PermissionError,match="Diff base"):
        bundle.inspect_workspace(root,guardian,"imported",head,base="f"*40,confirm=lambda *a:pytest.fail("bad base"))
    def revoke(*args):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        bundle.inspect_workspace(root,guardian,"imported",head,confirm=revoke)


def test_invalid_cli_never_opens_state(monkeypatch):
    monkeypatch.setattr(bundle,"open_managed_controller",lambda *a:pytest.fail("opened profile"))
    assert bundle.main(["import","relative","a"*64,"main","b"*40,"fixture"])==1
    assert bundle.main(["inspect","../bad","b"*40])==1


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER")!="1",
                    reason="Explicit native Git bundle parser gate")
def test_native_bundle_import(controller,input_bundle):
    result=invoke(controller,input_bundle)
    root,_,guardian=controller
    inspected=bundle.inspect_workspace(root,guardian,"imported",result["commit_sha"],
                                       base=input_bundle[2],confirm=lambda *a:True)
    assert len(inspected["history"])==2
    assert "print('after')" in inspected["diff"]
    assert not guardian.approvals
    print("NATIVE DEVELOPER BUNDLE IMPORT: PASS",flush=True)


def test_expanded_budget_refuses_publication(controller,input_bundle,parser,monkeypatch):
    monkeypatch.setattr(bundle,"MAX_EXPANDED",1)
    with pytest.raises(ValueError,match="Expanded Git object budget"):
        invoke(controller,input_bundle,confirm=lambda *a:pytest.fail("oversized objects"))
    assert not (controller[0]/"workspaces/imported").exists()


def test_select_branch_discards_unrelated_history(controller,input_bundle,parser):
    origin,path,base,head,_=input_bundle
    git(origin,"branch","selected",base)
    other=path.parent/"multi.bundle"
    git(origin,"bundle","create","--version=2",str(other),"refs/heads/main","refs/heads/selected","refs/tags/v1.0.0")
    result=invoke(controller,input_bundle,path=other,expected=digest(other.read_bytes()),branch="selected",head=base)
    root,_,guardian=controller
    dest=root/"workspaces/imported"
    assert result["original_branch"]=="selected" and result["branch"]=="main"
    assert git(dest,"rev-parse","HEAD").strip().decode()==base
    assert (dest/"main.py").read_bytes()==b"print('before')\n"
    assert not (dest/"data.bin").exists()
    assert not (dest/".git/objects"/head[:2]/head[2:]).exists()
    assert len(bundle.inspect_workspace(root,guardian,"imported",base,confirm=lambda *a:True)["history"])==1


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("operation", ["import", "inspect"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_bundle_specific_policy_required(controller,input_bundle,parser,monkeypatch,
                                         replacement,operation,phase):
    root,_,guardian=controller
    action=bundle.IMPORT_ACTION if operation=="import" else bundle.INSPECT_ACTION
    if operation=="inspect":
        invoke(controller,input_bundle)
    def revoke():
        allowed={"developer.execute"}
        if replacement=="allow":
            allowed.add(action)
        guardian.policy=Policy(allowed=frozenset(allowed),
            approval_required=frozenset({bundle.IMPORT_ACTION,bundle.INSPECT_ACTION}-{action}))
    if phase=="entry":
        revoke()
    else:
        require=guardian.require
        def changed(name,**kwargs):
            require(name,**kwargs)
            if name==action:
                revoke()
        monkeypatch.setattr(guardian,"require",changed)
    with pytest.raises(PermissionError,match="approval policy changed"):
        if operation=="import":
            invoke(controller,input_bundle)
        else:
            bundle.inspect_workspace(root,guardian,"imported",input_bundle[3],confirm=lambda *a:True)
    assert (root/"workspaces/imported").exists()==(operation=="inspect")
    if operation=="import" and phase=="entry":
        assert not parser
