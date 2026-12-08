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
