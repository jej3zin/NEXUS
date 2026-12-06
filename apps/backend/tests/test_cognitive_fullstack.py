"""Cognitive full-tree bridge and explicit native full-stack acceptance."""
import asyncio
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

import pytest

from nexus import developer_cognition as cognition, developer_learning as learning
from nexus.developer_import import IMPORT_ACTION
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from nexus.local_update_guardian import ACTION as VALIDATE_ACTION
from nexus.model_router import ModelCatalog, identity
from nexus.model_providers import OllamaCatalog
from test_developer_access import profile
from test_developer_cognition import Catalog, MODEL, DIGEST, inference, replacement

ROOT=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location("cognitive_cycle",ROOT/"scripts/local-ci/cognitive-cycle.py")
bridge=importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)
PATH=bridge.FIXTURE_PATH


@pytest.fixture
def repositories(tmp_path):
    original=tmp_path/"trusted"
    original.mkdir(mode=0o700)
    bridge.git(original,"init","--quiet","--object-format=sha1","--template=")
    path=original/PATH
    path.parent.mkdir(parents=True)
    path.write_bytes(b"export const value = 1;\n")
    (original/"untouched.txt").write_bytes(b"preserve\n")
    bridge.git(original,"add","--",PATH,"untouched.txt")
    bridge.git(original,"commit","--quiet","-m","base")
    base=bridge.oid(bridge.git(original,"rev-parse","HEAD"))
    directory=tmp_path/"run"
    directory.mkdir(mode=0o700)
    repo=bridge.initialize_repo(original,directory/"candidate.git",base)
    return original,repo,base,directory


def test_full_tree_candidate_preserves_unselected_blobs(repositories):
    original,repo,base,_=repositories
    before={PATH:bridge.read_blob(repo,base,PATH)}
    after={PATH:b"export const value = 2;\n"}
    head=bridge.commit_changes(repo,base,before,after,lambda:None,
                               ref="candidate",message="fixture")
    assert bridge.read_blob(repo,head,PATH)==after[PATH]
    assert bridge.git(repo,"show",head+":untouched.txt")==b"preserve\n"
    assert bridge.git(original,"rev-parse","HEAD").decode().strip()==base
    assert (original/PATH).read_bytes()==before[PATH]
    assert bridge.git(repo,"remote")==b""


@pytest.mark.parametrize("mode",["wrong-base-bytes","protected-path","same-value","revoked"])
def test_candidate_rejects_unapproved_changes(repositories,mode):
    _,repo,base,_=repositories
    before={PATH:bridge.read_blob(repo,base,PATH)}
    after={PATH:b"export const value = 2;\n"}
    def check():
        if mode=="revoked":
            raise PermissionError("Revoked")
    if mode=="wrong-base-bytes":
        before[PATH]=b"wrong\n"
    elif mode=="protected-path":
        before={"untouched.txt":b"preserve\n"}
        after={"untouched.txt":b"changed\n"}
    elif mode=="same-value":
        after=before.copy()
    with pytest.raises((ValueError,PermissionError)):
        bridge.commit_changes(repo,base,before,after,check,
                              ref="candidate",message="invalid")
    with pytest.raises(subprocess.CalledProcessError):
        bridge.git(repo,"rev-parse","--verify","refs/heads/candidate")


def controller_for(owner):
    return open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.execute","developer.read","learning.read",
                           "learning.write","models.configure",*cognition.PERMISSIONS}),
        approval_required=frozenset({IMPORT_ACTION,learning.ACTION,
            "developer.cognitive.candidate",VALIDATE_ACTION})))


def test_cognitive_bridge_imports_exact_blob_and_records_candidate(profile,repositories):
    root,_,owner,_=profile
    _,repo,base,directory=repositories
    guardian=controller_for(owner)
    result=asyncio.run(bridge.prepare(root,guardian,Catalog(),repo,base,[PATH],
        "Change value to two",MODEL,DIGEST,directory,
        confirm=lambda _:True,infer=inference(replacement(
            old="export const value = 1;",new="export const value = 2;",path=PATH))))
    assert result["integration_allowed"] is False
    assert bridge.read_blob(repo,result["head_sha"],PATH)==b"export const value = 2;\n"
    assert learning.summarize(root,guardian)["groups"][0]["pending"]==1
    assert (directory/"candidate.json").is_file()
    assert not (directory/"selected.tar").exists()


def test_refused_materialization_never_publishes_candidate(profile,repositories):
    root,_,owner,_=profile
    _,repo,base,directory=repositories
    guardian=controller_for(owner)
    with pytest.raises(PermissionError,match="candidate confirmation"):
        asyncio.run(bridge.prepare(root,guardian,Catalog(),repo,base,[PATH],
            "Change value to two",MODEL,DIGEST,directory,
            confirm=lambda doc:doc["operation"]!="materialize-candidate",
            infer=inference(replacement(old="export const value = 1;",
                        new="export const value = 2;",path=PATH))))
    assert not (directory/"candidate.json").exists()
    with pytest.raises(subprocess.CalledProcessError):
        bridge.git(repo,"rev-parse","--verify","refs/heads/candidate")


def test_fixture_restoration_requires_exact_trusted_tree(repositories):
    _,repo,base,directory=repositories
    head=bridge.commit_changes(repo,base,{PATH:bridge.read_blob(repo,base,PATH)},
        {PATH:b"export const value = 2;\n"},lambda:None,ref="candidate",message="not restored")
    with pytest.raises(PermissionError,match="exact trusted tree"):
        bridge.validate_fixture(None,None,repo,directory,None,base,{},base,head,
                                confirm=lambda _:pytest.fail("Unexpected validation"))


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_LIVE_FULLSTACK")!="1",
                    reason="Explicit native full-stack acceptance only")
def test_live_cognitive_fullstack(profile):
    if os.getuid()==0 or not sys.stdin.isatty():
        pytest.fail("Normal-user interactive terminal required; use pytest -s")
    trusted=os.environ["NEXUS_TRUSTED_SHA"]
    name=os.environ["NEXUS_LIVE_MODEL"]
    digest=os.environ["NEXUS_LIVE_DIGEST"]
    manifest=bridge.cycle.protected_manifest(trusted)
    assert bridge.oid(bridge.git(ROOT,"rev-parse","HEAD"))==trusted
    directory,reports=bridge.run_directory(Path(os.environ["NEXUS_FULLSTACK_STATE"]))
    print("CYCLE:",directory,flush=True)
    bridge.cycle.publish(directory,"controller-manifest.json",manifest)
    root,_,owner,_=profile
    guardian=controller_for(owner)
    catalog=ModelCatalog(root/"nexus.db")
    ident=identity(name,digest)
    installed=asyncio.run(OllamaCatalog().installed())
    rows=[row for row in installed if identity(row["name"],row["digest"])==ident]
    assert len(rows)==1
    assert bridge.confirm({"operation":"seed-controlled-regression-and-review-local-model",
                          "trusted_sha":trusted,"model_identity":ident,"path":PATH,
                          "integration_allowed":False})
    catalog.save(guardian,{"name":name,"digest":digest,"tasks":["coding"],
        "context_tokens":4096,"quantization":rows[0]["quantization_reported"],
        "device":"cpu","ram_mib":max(512,(rows[0]["size_bytes"]+1048575)//1048576+1024),
        "vram_mib":0,"quality":3,"latency":3},installed,0,True)
    from nexus.developer_access import managed_operation
    with managed_operation(root,guardian) as check:
        repo=bridge.initialize_repo(ROOT,directory/"candidate.git",trusted)
        seed=bridge.seed_fixture(repo,trusted,check)
    print("SEEDED BASE:",seed,flush=True)
    prepared=asyncio.run(bridge.prepare(root,guardian,catalog,repo,seed,[PATH],
        bridge.FIXTURE_GOAL,name,digest,directory,confirm=bridge.confirm))
    print("COGNITIVE FULL-TREE CANDIDATE",bridge.cycle.canonical(prepared).decode(),flush=True)
    units=[]
    def remember(unit):
        units.append(unit)
        print("UNIT:",unit,flush=True)
    try:
        result=bridge.validate_fixture(root,guardian,repo,directory,reports,trusted,manifest,
                   seed,prepared["head_sha"],confirm=bridge.confirm,on_unit=remember)
    finally:
        for unit in units:
            subprocess.run(["/usr/bin/journalctl","--user-unit",unit,"--no-pager","-o","cat","-n","100"],
                           check=False,timeout=60)
    assert result["state"]=="candidate_validated"
    assert [row["state"] for row in result["attempts"]]==["check_failed","validated"]
    assert result["learning_proposal"]["memory_written"] is False
    assert result["integration_allowed"] is False
    assert learning.summarize(root,guardian)["groups"][0]["pending"]==1
    print("LIVE COGNITIVE FULLSTACK PASS",bridge.cycle.canonical(result).decode(),flush=True)
