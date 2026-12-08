"""Real local Git fixtures; no managed state, inference or source execution."""
import importlib.util
import hashlib
from pathlib import Path
import subprocess

import pytest

spec=importlib.util.spec_from_file_location("source_inventory",Path(__file__).with_name("source-inventory.py"))
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
PY="apps/backend/nexus/example.py"
TS="apps/desktop/src/example.ts"
SOURCE=b"import os\nclass A: pass\ndef run():\n    raise RuntimeError('never execute')\n"


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        return subprocess.run(["/usr/bin/git","-C",str(tmp_path),"-c","user.name=Fixture",
                               "-c","user.email=fixture@localhost",*args],check=True,
                              capture_output=True).stdout
    git("init","--quiet","--object-format=sha1")
    def commit(files):
        for name,data in files.items():
            path=tmp_path/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
        git("add","--all")
        git("commit","--quiet","-m","fixture")
        return git("rev-parse","HEAD").decode().strip()
    return tmp_path,git,commit


def test_inventory_exact_commit_not_worktree(repo):
    root,git,commit=repo
    head=commit({PY:SOURCE,TS:b"export const x = 1;\n"})
    (root/PY).write_text("different working tree")
    before=git("status","--porcelain")
    result=module.inventory(root,head,[TS,PY],confirmed=True)
    assert result["commit"]==head
    assert result["execution_performed"] is result["integration_allowed"] is False
    assert result["parsed"]==1 and result["text_only"]==1 and result["requires_review"]==0
    row=result["files"][0]
    assert row["sha256"]==hashlib.sha256(SOURCE).hexdigest()
    assert row["git_blob"]==git("rev-parse",head+":"+PY).decode().strip()
    assert row["top_level_functions"]==row["top_level_classes"]==row["top_level_imports"]==1
    assert git("status","--porcelain")==before and git("rev-parse","HEAD").decode().strip()==head


@pytest.mark.parametrize("paths", [[],[PY,PY],["../bad.py"],["apps/backend/nexus/../bad.py"],
    ["apps/backend/nexus/*.py"],["apps/backend/nexus/.env"],["app/backend/legacy.py"],
    ["apps/backend/nexus/secret.txt"],["apps/backend/nexus/a.py"]*33])
def test_bad_selection_never_reads_git(repo,monkeypatch,paths):
    root,_,_=repo
    monkeypatch.setattr(module,"git",lambda *a,**k:pytest.fail("Unexpected Git read"))
    with pytest.raises(ValueError):
        module.inventory(root,"a"*40,paths,confirmed=True)


def test_confirmation_and_revision_checked_before_git(repo,monkeypatch):
    root,_,_=repo
    monkeypatch.setattr(module,"git",lambda *a,**k:pytest.fail("Unexpected Git read"))
    with pytest.raises(PermissionError):
        module.inventory(root,"a"*40,[PY])
    with pytest.raises(ValueError):
        module.inventory(root,"HEAD",[PY],confirmed=True)


@pytest.mark.parametrize("source,status",[(b"def broken(", "invalid_syntax"),
    (b"\xff", "invalid_encoding"),(b"\0", "invalid_text")])
def test_invalid_source_is_advisory(repo,source,status):
    root,_,commit=repo
    result=module.inventory(root,commit({PY:source}),[PY],confirmed=True)
    assert result["files"][0]["status"]==status and result["requires_review"]==1


def test_nonordinary_blob_refused(repo):
    root,git,commit=repo
    commit({PY:SOURCE})
    path=root/PY
    path.unlink()
    path.symlink_to("/etc/passwd")
    git("add","--all")
    git("commit","--quiet","-m","symlink")
    head=git("rev-parse","HEAD").decode().strip()
    with pytest.raises(ValueError,match="ordinary"):
        module.inventory(root,head,[PY],confirmed=True)


def test_size_limit_and_total_limit(repo,monkeypatch):
    root,_,commit=repo
    head=commit({PY:SOURCE,TS:b"x"*64})
    monkeypatch.setattr(module,"MAX_FILE",len(SOURCE)-1)
    with pytest.raises(ValueError,match="byte budget"):
        module.inventory(root,head,[PY],confirmed=True)
    monkeypatch.setattr(module,"MAX_FILE",65536)
    monkeypatch.setattr(module,"MAX_TOTAL",len(SOURCE)+63)
    with pytest.raises(ValueError,match="byte budget"):
        module.inventory(root,head,[PY,TS],confirmed=True)


def test_missing_path_and_noncommit(repo):
    root,git,commit=repo
    head=commit({PY:SOURCE})
    with pytest.raises(ValueError,match="ordinary"):
        module.inventory(root,head,[TS],confirmed=True)
    oid=git("rev-parse",head+":"+PY).decode().strip()
    with pytest.raises(ValueError,match="commit object"):
        module.inventory(root,oid,[PY],confirmed=True)


def test_bounded_git_stdout(repo):
    root,git,commit=repo
    head=commit({PY:SOURCE})
    oid=git("rev-parse",head+":"+PY).decode().strip()
    with pytest.raises(ValueError,match="output exceeds"):
        module.git(root,"cat-file","blob",oid,maximum=2)


def test_blob_identity_mismatch(repo,monkeypatch):
    root,_,commit=repo
    head=commit({PY:SOURCE})
    original=module.git
    def tampered(repo,*args,**kwargs):
        data=original(repo,*args,**kwargs)
        return b"x"*len(data) if args[:2]==("cat-file","blob") else data
    monkeypatch.setattr(module,"git",tampered)
    with pytest.raises(ValueError,match="blob identity"):
        module.inventory(root,head,[PY],confirmed=True)


def test_diagnosis_bound_to_exact_source_and_no_execution(repo):
    root,git,commit=repo
    source=(b"import subprocess\n"
            b"raise RuntimeError('DO_NOT_EXECUTE')\n"
            b"def f(a=[], *, b={}):\n"
            b"    try:\n"
            b"        subprocess.run('SECRET_LITERAL', shell=True)\n"
            b"    except:\n"
            b"        pass\n"
            b"    except Exception:\n"
            b"        ...\n")
    # Separate handlers: a bare except must come last.
    source=source.replace(b"    except:\n        pass\n    except Exception:\n        ...\n",
                          b"    except Exception:\n        ...\n    except:\n        pass\n")
    head=commit({PY:source,TS:b"const x = 1;\n"})
    before=git("status","--porcelain")
    report=module.inventory(root,head,[TS,PY],confirmed=True,diagnose=True)
    row=report["files"][0]
    assert row["sha256"]==hashlib.sha256(source).hexdigest()
    assert row["status"]=="parsed" and row["diagnostic_coverage"]=="python"
    assert [(f["line"],f["rule"]) for f in row["findings"]]==[
        (3,"PY_MUTABLE_DEFAULT"),(5,"PY_LITERAL_SHELL"),
        (6,"PY_SILENT_HANDLER"),(8,"PY_BARE_EXCEPT"),(8,"PY_SILENT_HANDLER")]
    assert report["finding_count"]==5 and report["files_with_findings"]==1
    assert report["repair_authorized"] is report["execution_performed"] is report["integration_allowed"] is False
    assert report["files"][1]["diagnostic_coverage"]=="text_only"
    assert report["files"][1]["findings"]==[]
    assert "SECRET_LITERAL" not in str(report) and "DO_NOT_EXECUTE" not in str(report)
    assert git("status","--porcelain")==before


@pytest.mark.parametrize("source,rule,line",[(b"return 1\n","PY_SYNTAX",1),
    (b"def f(x,x): pass\n","PY_SYNTAX",1),(b"def f(\n","PY_SYNTAX",1),
    (b"\xff","PY_ENCODING",None),(b"\0","PY_NUL",None)])
def test_diagnostic_errors_are_fixed_metadata(repo,source,rule,line):
    root,_,commit=repo
    row=module.inventory(root,commit({PY:source}),[PY],confirmed=True,diagnose=True)["files"][0]
    assert row["findings"][0]["rule"]==rule
    assert row["findings"][0]["line"]==line
    assert row["finding_count"]==1 and not row["findings_truncated"]


def test_diagnostic_findings_limit_is_explicit(repo):
    root,_,commit=repo
    source=b"".join(("def f%d(a=[]): pass\n"%i).encode() for i in range(40))
    row=module.inventory(root,commit({PY:source}),[PY],confirmed=True,diagnose=True)["files"][0]
    assert row["finding_count"]==40 and len(row["findings"])==32
    assert row["findings_truncated"] is True
    assert [f["line"] for f in row["findings"]]==list(range(1,33))


def test_diagnosis_does_not_invent_findings_or_change_default(repo):
    root,_,commit=repo
    head=commit({PY:b"def f(a=None):\n    try:\n        return a\n    except ValueError:\n        pass\n"})
    normal=module.inventory(root,head,[PY],confirmed=True)
    assert "findings" not in normal["files"][0] and "diagnostic_version" not in normal
    report=module.inventory(root,head,[PY],confirmed=True,diagnose=True)
    assert report["finding_count"]==0
    assert report["files"][0]["findings"]==[]


def test_diagnostic_option_requires_boolean_before_read(repo,monkeypatch):
    root,_,_=repo
    monkeypatch.setattr(module,"git",lambda *a,**k:pytest.fail("Unexpected Git read"))
    with pytest.raises(ValueError,match="diagnostic option"):
        module.inventory(root,"a"*40,[PY],confirmed=True,diagnose="true")


def test_proposal_exact_independent_candidate_and_no_source_write(repo):
    import json
    root,git,commit=repo
    source=b"def f():\n    try:\n        fail()\n    except Exception:\n        pass\n"
    head=commit({PY:source})
    (root/PY).write_text("uncommitted changes")
    before=git("status","--porcelain")
    report=module.inventory(root,head,[PY],confirmed=True,diagnose=True,propose=True)
    row=report["files"][0]
    p=row["proposals"][0]
    assert p["edit"]=={"line":5,"byte_column":8,"old":"pass","new":"raise"}
    assert p["base_sha256"]==hashlib.sha256(source).hexdigest()
    assert p["base_git_blob"]==git("rev-parse",head+":"+PY).decode().strip()
    assert p["candidate_sha256"]==hashlib.sha256(source.replace(b"pass",b"raise")).hexdigest()
    identity=p.copy()
    digest=identity.pop("proposal_sha256")
    assert digest==hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()
    assert p["approval_required"] is p["behavior_change"] is True
    assert p["execution_allowed"] is report["execution_performed"] is report["candidate_written"] is report["repair_authorized"] is report["integration_allowed"] is False
    assert report["proposal_count"]==1 and report["manual_review_count"]==0
    assert (root/PY).read_text()=="uncommitted changes" and git("status","--porcelain")==before


@pytest.mark.parametrize("source",[
    b"def f(a=[]): pass\n",
    b"try:\n    fail()\nexcept:\n    pass\n",
    b"try:\n    fail()\nexcept BaseException:\n    pass\n",
    b"try:\n    fail()\nexcept Exception: pass\n",
    b"try:\n    fail()\nexcept Exception:\n    pass # intentional\n",
    b"try:\r\n    fail()\r\nexcept Exception:\r\n    pass\r\n",
    b"try:\n    fail()\nexcept Exception:\n    ...\n",
    b"return 1\n",
    b"\xff",
])
def test_ambiguous_or_other_findings_remain_manual(repo,source):
    root,_,commit=repo
    report=module.inventory(root,commit({PY:source}),[PY],confirmed=True,diagnose=True,propose=True)
    assert report["proposal_count"]==0
    assert report["manual_review_count"]==report["finding_count"]>0


def test_proposal_cap_and_independence(repo):
    root,_,commit=repo
    source=b"".join(("def f%d():\n    try:\n        fail()\n    except Exception:\n        pass\n"%i).encode() for i in range(10))
    report=module.inventory(root,commit({PY:source}),[PY],confirmed=True,diagnose=True,propose=True)
    rows=report["files"][0]["proposals"]
    assert len(rows)==8 and report["manual_review_count"]==2
    assert report["proposals_independent"] is True
    assert len({p["base_sha256"] for p in rows})==1
    assert len({p["candidate_sha256"] for p in rows})==8


def test_truncated_findings_never_generate_candidate(repo):
    root,_,commit=repo
    source=b"".join(("def f%d():\n    try:\n        fail()\n    except Exception:\n        pass\n"%i).encode() for i in range(33))
    report=module.inventory(root,commit({PY:source}),[PY],confirmed=True,diagnose=True,propose=True)
    assert report["proposal_count"]==0 and report["manual_review_count"]==33


def test_proposal_scope_required_before_git(repo,monkeypatch):
    root,_,_=repo
    monkeypatch.setattr(module,"git",lambda *a,**k:pytest.fail("Unexpected Git read"))
    with pytest.raises(ValueError,match="require diagnostics"):
        module.inventory(root,"a"*40,[PY],confirmed=True,propose=True)
    with pytest.raises(ValueError,match="diagnostic option"):
        module.inventory(root,"a"*40,[PY],confirmed=True,diagnose=True,propose=1)


def test_proposals_not_generated_by_default_or_for_text_only(repo):
    root,_,commit=repo
    head=commit({PY:b"try:\n    fail()\nexcept Exception:\n    pass\n",TS:b"const x = 1;\n"})
    report=module.inventory(root,head,[PY],confirmed=True,diagnose=True)
    assert "proposals" not in report["files"][0]
    report=module.inventory(root,head,[TS],confirmed=True,diagnose=True,propose=True)
    assert report["proposal_count"]==report["manual_review_count"]==0


# This intentionally synthetic, reviewed fixture is the only source executed
# by the functional test. The production verifier never executes source.
FIXTURE = b"def f(fail):\n    try:\n        return fail()\n    except Exception:\n        pass\n"
CORRECTED = b"def f(fail):\n    try:\n        return fail()\n    except Exception:\n        raise\n"


def candidate_fixture(repo):
    root,git,commit=repo
    base=commit({PY:FIXTURE})
    proposal=module.inventory(root,base,[PY],confirmed=True,diagnose=True,propose=True)["files"][0]["proposals"][0]
    return root,git,commit,base,proposal


def test_verify_exact_candidate_and_controlled_behavior(repo):
    root,git,commit,base,proposal=candidate_fixture(repo)
    head=commit({PY:CORRECTED})
    (root/PY).write_text("not the candidate")
    before=git("status","--porcelain")
    result=module.verify_candidate(root,base,head,PY,proposal["proposal_sha256"],confirmed=True)
    assert result["state"]=="exact_candidate_verified"
    assert result["candidate_sha256"]==hashlib.sha256(CORRECTED).hexdigest()
    assert result["functional_validation"]=="not_performed"
    assert result["execution_performed"] is result["repair_authorized"] is result["integration_allowed"] is result["candidate_written"] is False
    assert git("status","--porcelain")==before
    assert git("rev-parse","HEAD").decode().strip()==head
    # Independently check the known fixture's behavior, not arbitrary Git code.
    original,corrected={},{}
    exec(compile(FIXTURE,"trusted-fixture","exec"),original)
    exec(compile(CORRECTED,"trusted-fixture","exec"),corrected)
    sentinel=RuntimeError("fixture exception")
    def fail():
        raise sentinel
    assert original["f"](lambda: 42)==corrected["f"](lambda: 42)==42
    assert original["f"](fail) is None
    with pytest.raises(RuntimeError) as error:
        corrected["f"](fail)
    assert error.value is sentinel


@pytest.mark.parametrize("kind",["extra-path","extra-bytes","wrong-parent","mode","wrong-digest","noncommit"])
def test_verify_candidate_refuses_unbound_changes(repo,kind):
    root,git,commit,base,proposal=candidate_fixture(repo)
    digest=proposal["proposal_sha256"]
    if kind=="wrong-parent":
        commit({TS:b"const x = 1;\n"})
    files={PY:CORRECTED}
    if kind=="extra-path":
        files[TS]=b"const x = 1;\n"
    if kind=="extra-bytes":
        files[PY]+=b"\n"
    head=commit(files)
    if kind=="mode":
        git("update-index","--chmod=+x",PY)
        git("commit","--quiet","--amend","--no-edit")
        head=git("rev-parse","HEAD").decode().strip()
    if kind=="wrong-digest":
        digest="0"*64
    if kind=="noncommit":
        head=git("rev-parse",head+":"+PY).decode().strip()
    before=git("status","--porcelain")
    with pytest.raises(ValueError):
        module.verify_candidate(root,base,head,PY,digest,confirmed=True)
    assert git("status","--porcelain")==before


@pytest.mark.parametrize("confirmed,candidate,digest,error",[
    (False,"b"*40,"c"*64,PermissionError),
    (True,"HEAD","c"*64,ValueError),
    (True,"a"*40,"c"*64,ValueError),
    (True,"b"*40,"invalid",ValueError),
])
def test_candidate_confirmation_and_identities_precede_git(repo,monkeypatch,confirmed,candidate,digest,error):
    root,_,_=repo
    monkeypatch.setattr(module,"git",lambda *a,**k:pytest.fail("Unexpected Git read"))
    with pytest.raises(error):
        module.verify_candidate(root,"a"*40,candidate,PY,digest,confirmed=confirmed)
