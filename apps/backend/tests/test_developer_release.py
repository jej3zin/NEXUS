"""Local release export: real Git bundle and exact build artifacts."""
import os
import subprocess

import pytest

from nexus import developer_release as release
from nexus.developer import DeveloperStore
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_build import project, compiler, invoke
from test_developer_workspace import git


@pytest.fixture
def candidate(project, compiler):
    root,owner,_,head,_=project
    built=invoke(project)
    guardian=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({release.ACTION})))
    store=DeveloperStore(root/"nexus.db")
    key=store.create("release","Local release","Changes under review")
    store.change(key,"open","")
    return root,owner,guardian,store,key,head,built["manifest_sha256"]


def export(candidate, *, confirm=lambda *a:True, **overrides):
    root,_,guardian,_,key,head,manifest=candidate
    args=dict(key=key,workspace="fixture",head=head,tag="v1.2.3",kind="python",
              build="artifact",manifest_sha=manifest)
    args.update(overrides)
    return release.export_release(root,guardian,**args,confirm=confirm)


def directory(candidate):
    return candidate[0]/"developer-releases/fixture--v1.2.3"


def test_export_exact_build_and_real_tag(candidate,tmp_path):
    root,_,guardian,store,key,head,manifest=candidate
    scopes=[]
    result=export(candidate,confirm=lambda *args:scopes.append(args) or True)
    dest=directory(candidate)
    receipt=result["receipt_sha256"]
    assert scopes[0][0]=="developer-release:"+receipt
    assert result["record_id"]==key and result["commit_sha"]==head
    assert result["authorization_to_execute"] is False and result["installed"] is False
    assert result["published_remotely"] is False
    assert release.verify_release(dest,receipt)["tag"]=="v1.2.3"
    assert (dest/"bytecode.zip").read_bytes()==(root/"developer-builds/artifact/bytecode.zip").read_bytes()
    assert digest((dest/"build-manifest.json").read_bytes())==manifest
    assert b"Changes under review" in (dest/"RELEASE-NOTES.md").read_bytes()
    assert subprocess.run(["sha256sum","-c","SHA256SUMS"],cwd=dest,capture_output=True).returncode==0
    # Import only the generated, verified fixture bundle into a fresh empty repo.
    recovered=tmp_path/"recovered"
    recovered.mkdir(mode=0o700)
    git(recovered,"init","--bare","--quiet","--template=")
    git(recovered,"fetch",str(dest/"history.bundle"),
        "refs/heads/main:refs/heads/main","refs/tags/v1.2.3:refs/tags/v1.2.3")
    assert git(recovered,"rev-parse","refs/tags/v1.2.3").strip().decode()==head
    assert git(recovered,"show","refs/tags/v1.2.3:main.py")== (root/"workspaces/fixture/main.py").read_bytes()
    assert git(root/"workspaces/fixture","tag","--list")==b""
    assert store.list()[0]["state"]=="open" and not guardian.approvals
    with pytest.raises(FileExistsError):
        export(candidate,confirm=lambda *a:pytest.fail("duplicate version confirmed"))


@pytest.mark.parametrize("tag",["../v1","v01.2.3","v1.2","-bad","v1.2.3-rc"])
def test_invalid_tag_never_confirms(candidate,tag):
    with pytest.raises(ValueError):
        export(candidate,tag=tag,confirm=lambda *a:pytest.fail("invalid tag"))


def test_wrong_build_and_head_refused(candidate):
    with pytest.raises(PermissionError):
        export(candidate,manifest_sha="f"*64,confirm=lambda *a:pytest.fail("wrong manifest"))
    with pytest.raises(PermissionError):
        export(candidate,head="f"*40,confirm=lambda *a:pytest.fail("wrong head"))
    assert not directory(candidate).exists()


def test_refusal_and_revocation_leave_no_release(candidate):
    with pytest.raises(PermissionError,match="confirmation"):
        export(candidate,confirm=lambda *a:False)
    def revoke(*args):
        candidate[1].set_stopped(True)
        candidate[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        export(candidate,confirm=revoke)
    assert not directory(candidate).exists()
    assert not list(candidate[0].parents[3].glob(".developer-release-*"))


def test_changed_record_during_confirmation(candidate):
    def change(*args):
        candidate[3].change(candidate[4],"comment","Updated notes")
        return True
    with pytest.raises(PermissionError,match="record changed"):
        export(candidate,confirm=change)
    assert not directory(candidate).exists()


def test_changed_build_during_confirmation(candidate):
    def change(*args):
        (candidate[0]/"developer-builds/artifact/bytecode.zip").write_bytes(b"changed")
        return True
    with pytest.raises((ValueError,PermissionError)):
        export(candidate,confirm=change)
    assert not directory(candidate).exists()


@pytest.mark.parametrize("filename",["history.bundle","SHA256SUMS","RELEASE-NOTES.md","release.json","bytecode.zip"])
def test_tampered_release_refused(candidate,filename):
    result=export(candidate)
    (directory(candidate)/filename).write_bytes(b"tampered")
    with pytest.raises((ValueError,PermissionError)):
        release.verify_release(directory(candidate),result["receipt_sha256"])


def test_release_survives_managed_recovery(candidate):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory,prepare_state
    result=export(candidate)
    state=candidate[0].parents[1]
    manager=candidate[0].parents[3]
    target=Candidate(state.name,"b"*40)
    (manager/"releases"/target.head_sha).mkdir(mode=0o700)
    files,dirs=inventory(state)
    recovered=prepare_state(manager,target,config_paths=tuple(sorted(files)))["state"]
    release_dir=recovered/"nexus/foundation/developer-releases/fixture--v1.2.3"
    assert release.verify_release(release_dir,result["receipt_sha256"])["commit_sha"]==candidate[5]
    assert inventory(recovered)==(files,dirs)


def test_invalid_cli_never_opens_state(monkeypatch):
    monkeypatch.setattr(release,"open_managed_controller",lambda *a:pytest.fail("opened state"))
    assert release.main(["verify","fixture","../tag","a"*64])==1
    assert release.main(["export","bad","fixture","a"*40,"v1.2.3","python","artifact","b"*64])==1


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER")!="1",
                    reason="Explicit native build/Arch release gate")
def test_native_arch_release_with_real_sandbox(profile,tmp_path):
    from test_developer_arch_package import make_build, invoke as package
    built=make_build(profile,tmp_path)
    arch=package(built)
    root,owner,_,head,manifest=built
    guardian=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({release.ACTION})))
    store=DeveloperStore(root/"nexus.db")
    key=store.create("release","Native release","Offline C package")
    store.change(key,"open","")
    result=release.export_release(root,guardian,key,"fixture",head,"v1.0.0",
                                  "native","native",manifest,arch="arch",
                                  arch_sha=arch["receipt_sha256"],confirm=lambda *a:True)
    dest=root/"developer-releases/fixture--v1.0.0"
    verified=release.verify_release(dest,result["receipt_sha256"])
    assert verified["arch_receipt_sha256"]==arch["receipt_sha256"]
    assert (dest/arch["filename"]).read_bytes()==(root/"developer-exports/arch"/arch["filename"]).read_bytes()
    assert not (dest/"program").stat().st_mode & 0o111
    assert verified["installed"] is False
    print("NATIVE DEVELOPER RELEASE: PASS",flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_release_specific_policy_required(candidate,monkeypatch,replacement,phase):
    guardian=candidate[2]
    def revoke():
        allowed={"developer.execute"}
        if replacement=="allow":
            allowed.add(release.ACTION)
        guardian.policy=Policy(allowed=frozenset(allowed))
    if phase=="entry":
        revoke()
    else:
        require=guardian.require
        def changed(name,**kwargs):
            require(name,**kwargs)
            if name==release.ACTION:
                revoke()
        monkeypatch.setattr(guardian,"require",changed)
    with pytest.raises(PermissionError,match="approval policy changed"):
        export(candidate)
    assert not directory(candidate).exists()


@pytest.mark.parametrize("replacement", ["deny", "allow"])
def test_cli_release_verify_rejects_revoked_policy(candidate,monkeypatch,capsys,replacement):
    result=export(candidate)
    root,_,guardian,*_=candidate
    guardian.policy=Policy(allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({release.VERIFY_ACTION}))
    monkeypatch.setattr(release,"open_managed_controller",lambda actions:(root,guardian))
    monkeypatch.setattr(release,"confirm",lambda *a:True)
    require=guardian.require
    def changed(name,**kwargs):
        require(name,**kwargs)
        if name==release.VERIFY_ACTION:
            allowed={"developer.execute"}
            if replacement=="allow":
                allowed.add(name)
            guardian.policy=Policy(allowed=frozenset(allowed))
    monkeypatch.setattr(guardian,"require",changed)
    monkeypatch.setattr(release,"verify_release",lambda *a:pytest.fail("Verification after revocation"))
    # check before the verification itself is mandatory.
    assert release.main(["verify","fixture","v1.2.3",result["receipt_sha256"]])==1
    assert "approval policy changed" in capsys.readouterr().err
