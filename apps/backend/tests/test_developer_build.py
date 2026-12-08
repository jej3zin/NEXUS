"""Python artifact build: exact commit, fixed compiler, integrity and recovery."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import zipfile

import pytest

from nexus import developer_build as build
from nexus import developer_workspace as ws
from nexus.developer_import import IMPORT_ACTION, stage_import
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_import import archive

SOURCE = b"raise RuntimeError('must never execute source during build')\n"


def make_project(profile, tmp_path, content=SOURCE):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({IMPORT_ACTION, ws.ACTION, build.ACTION})))
    source = tmp_path / "build-source.tar"
    sha = archive(source, [("main.py", tarfile.REGTYPE, content),
                           ("data.bin", tarfile.REGTYPE, b"\x00\xff"),
                           ("empty", tarfile.DIRTYPE, b"")])
    stage_import(root, guardian, "original", source, sha, confirm=lambda scope: True)
    receipt = digest((root / "source-imports/original/receipt.json").read_bytes())
    head = ws.promote_draft(root, guardian, "original", "fixture", receipt,
                            confirm=lambda scope: True)["commit_sha"]
    return root, owner, guardian, head, receipt


@pytest.fixture
def project(profile, tmp_path):
    return make_project(profile, tmp_path)


def invoke(project, *, confirm=lambda scope: True, **overrides):
    root, _, guardian, head, receipt = project
    args = dict(workspace_name="fixture", head=head, source_name="original",
                receipt_sha=receipt, build_name="artifact")
    args.update(overrides)
    return build.build_python(root, guardian, **args, confirm=confirm)


@pytest.fixture
def compiler(monkeypatch):
    """Execute only the trusted compiler program on fixture bytes; no isolation claim."""
    calls = []
    def execute(command, output_parent, check, deadline, *, artifact):
        check()
        calls.append(command)
        assert artifact and "--unshare-all" in command
        source = Path(command[command.index("/workspace") - 1]) / "source.tar"
        output = Path(command[command.index("/out") - 1]) / "bytecode.zip"
        script = build.COMPILE_SCRIPT.replace("'/workspace/source.tar'", repr(str(source)))
        script = script.replace("'/out/bytecode.zip'", repr(str(output)))
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", script],
                              capture_output=True, text=True, timeout=10, umask=0o077)
        check()
        return {"exit_code": proc.returncode, "log": proc.stdout + proc.stderr}
    monkeypatch.setattr(build, "_execute_command", execute)
    return calls


def test_python_build_matches_reviewed_commit_and_never_executes_source(project, compiler):
    root, _, guardian, head, receipt = project
    scopes = []
    result = invoke(project, confirm=lambda scope: scopes.append(scope) or True)
    directory = root / "developer-builds/artifact"
    assert len(compiler) == 1
    assert result["commit_sha"] == head and result["source_receipt_sha256"] == receipt
    assert result["installed"] is False
    assert scopes[0].startswith(f"python-build:fixture:{head}:")
    manifest = build.verify_build(directory, result["manifest_sha256"])
    assert manifest["compiler"]["files"] == 1
    with zipfile.ZipFile(directory / "bytecode.zip") as archive:
        assert archive.namelist() == ["main.pyc"]
        assert archive.read("main.pyc")[4:8] == b"\x03\0\0\0"
    with tarfile.open(directory / "source.tar") as archive:
        assert archive.extractfile("main.py").read() == SOURCE
        assert archive.extractfile("data.bin").read() == b"\x00\xff"
    assert not guardian.approvals
    assert (root / "workspaces/fixture/main.py").read_bytes() == SOURCE
    with pytest.raises(FileExistsError):
        invoke(project)


def test_wrong_head_denied_before_confirmation(project, compiler):
    with pytest.raises(PermissionError, match="identity changed"):
        invoke(project, head="c"*40, confirm=lambda scope: pytest.fail("wrong head"))
    assert not compiler


def test_refused_confirmation_never_runs_compiler(project, compiler):
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(project, confirm=lambda scope: False)
    assert not compiler
    assert not (project[0] / "developer-builds").exists()


def test_revocation_during_confirmation(project, compiler):
    def revoke(scope):
        project[1].set_stopped(True)
        project[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        invoke(project, confirm=revoke)
    assert not compiler


def test_wrong_reviewed_tree_rejected(project, compiler, tmp_path):
    root, _, guardian, _, _ = project
    source = tmp_path / "other.tar"
    sha = archive(source, [("main.py", tarfile.REGTYPE, b"other\n")])
    stage_import(root, guardian, "other", source, sha, confirm=lambda scope: True)
    receipt = digest((root / "source-imports/other/receipt.json").read_bytes())
    with pytest.raises(PermissionError, match="Commit tree differs"):
        invoke(project, source_name="other", receipt_sha=receipt,
               confirm=lambda scope: pytest.fail("wrong tree"))
    assert not compiler


def test_syntax_failure_never_publishes(profile, tmp_path, compiler):
    project = make_project(profile, tmp_path, b"def invalid(\n")
    with pytest.raises(ValueError, match="compilation failed"):
        invoke(project)
    assert not (project[0] / "developer-builds/artifact").exists()
    assert not list(project[0].parents[3].glob(".developer-build-*"))


def test_revocation_after_compiler_blocks_artifact(project, compiler, monkeypatch):
    real = build._execute_command
    def revoke(*args, **kwargs):
        result = real(*args, **kwargs)
        project[1].set_stopped(True)
        return result
    monkeypatch.setattr(build, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        invoke(project)
    assert not (project[0] / "developer-builds/artifact").exists()


@pytest.mark.parametrize("name", ["source.tar", "bytecode.zip", "manifest.json"])
def test_tampered_artifact_rejected(project, compiler, name):
    result = invoke(project)
    directory = project[0] / "developer-builds/artifact"
    (directory / name).write_bytes(b"changed")
    with pytest.raises((ValueError, PermissionError)):
        build.verify_build(directory, result["manifest_sha256"])


def test_build_recovered_with_exact_artifact_hashes(project, compiler):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root = project[0]
    result = invoke(project)
    state, manager = root.parents[1], root.parents[3]
    candidate = Candidate(state.name, "b"*40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    recovered = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    directory = recovered / "nexus/foundation/developer-builds/artifact"
    assert build.verify_build(directory, result["manifest_sha256"])["commit_sha"] == project[3]
    assert inventory(recovered) == (files, dirs)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit isolated native compiler test required")
def test_native_python_build_in_bubblewrap(project):
    result = invoke(project)
    directory = project[0] / "developer-builds/artifact"
    manifest = build.verify_build(directory, result["manifest_sha256"])
    assert manifest["compiler"]["files"] == 1 and manifest["installed"] is False
    assert (project[0] / "workspaces/fixture/main.py").read_bytes() == SOURCE
    print("NATIVE DEVELOPER PYTHON BUILD: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_specific_approval_policy_remains_required(project, compiler, monkeypatch, replacement, phase):
    guardian = project[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(build.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == build.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(project, confirm=confirm)
    assert not (project[0] / "developer-builds/artifact").exists()
    assert not compiler
