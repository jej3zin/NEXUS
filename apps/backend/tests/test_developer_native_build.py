"""Native C build acceptance; real compiler on synthetic code, never run the binary."""
import os
import hashlib
import json
import stat
from types import SimpleNamespace
from pathlib import Path
import shutil
import subprocess
import tarfile

import pytest

from nexus import developer_native_build as native
from nexus import developer_workspace as ws
from nexus.developer_import import IMPORT_ACTION, stage_import
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_import import archive

SOURCES = {"main.c": b'#include "helper.h"\nint main(void) { return value() == 42 ? 0 : 1; }\n',
           "helper.h": b"int value(void);\n",
           "src/helper.c": b'#include "helper.h"\nint value(void) { return 42; }\n'}


def make_project(profile, tmp_path, sources=None):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({IMPORT_ACTION, ws.ACTION, native.ACTION})))
    files = SOURCES if sources is None else sources
    path = tmp_path / "native.tar"
    sha = archive(path, [(name, tarfile.REGTYPE, value) for name, value in files.items()])
    stage_import(root, guardian, "original", path, sha, confirm=lambda scope: True)
    receipt = digest((root / "source-imports/original/receipt.json").read_bytes())
    head = ws.promote_draft(root, guardian, "original", "fixture", receipt,
                            confirm=lambda scope: True)["commit_sha"]
    return root, owner, guardian, head, receipt


def single_guest_uid(mapping, uid, overflow):
    return (type(uid) is int and uid > 0 and type(overflow) is int
            and overflow > 0 and uid != overflow
            and len(mapping) == 1 and len(mapping[0]) == 3
            and mapping[0][0] == uid and mapping[0][1] >= 0
            and mapping[0][2] == 1)


def adapt_guest_compiler_fixture(monkeypatch):
    """Adapt only synthetic workflow tests, never real native acceptance.

    The trusted outer executor has independently verified the host driver.
    A rootless user namespace can render its owner as the overflow UID.
    Keep production admission fail-closed and simulate only that metadata
    difference in tests that already replace the command executor.
    """
    proof = os.environ.get("NEXUS_TEST_COMPILER_HOST_PROOF")
    if proof is None or os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") == "1":
        return
    evidence = json.loads(proof)
    assert set(evidence) == {"path","uid","mode","sha256","overflow_uid"}
    assert evidence["uid"] == 0
    executable = Path("/usr/bin/cc").resolve(strict=True)
    info = executable.stat()
    assert str(executable) == evidence["path"]
    assert info.st_mode == evidence["mode"]
    assert 0 < info.st_size <= 128 * 1024**2
    assert os.statvfs(executable).f_flag & os.ST_RDONLY
    with executable.open("rb") as stream:
        assert hashlib.file_digest(stream,"sha256").hexdigest() == evidence["sha256"]
    if info.st_uid == 0:
        assert native.validate_compiler_target(executable,info) == str(executable)
        return
    # The outside column can refer to an intermediate namespace, not the
    # initial host namespace. Require a single mapped non-root guest UID,
    # plus the independently verified host identity and observed overflow.
    mapping = [tuple(map(int,line.split())) for line in
               Path("/proc/self/uid_map").read_text().splitlines()]
    assert single_guest_uid(mapping,os.getuid(),evidence["overflow_uid"])
    assert info.st_uid == evidence["overflow_uid"]
    assert info.st_uid != os.getuid()
    with pytest.raises(ValueError,match="Unsupported native compiler target"):
        native.validate_compiler_target(executable,info)
    validated = native.validate_compiler_target(executable,
                      SimpleNamespace(st_mode=info.st_mode,st_uid=0))
    monkeypatch.setattr(native,"compiler_executable",lambda:validated)


@pytest.fixture
def project(profile, tmp_path, monkeypatch):
    adapt_guest_compiler_fixture(monkeypatch)
    return make_project(profile, tmp_path)


def invoke(project, *, confirm=lambda scope: True, **overrides):
    root, _, guardian, head, receipt = project
    args = dict(workspace_name="fixture", head=head, source_name="original",
                receipt_sha=receipt, build_name="native")
    args.update(overrides)
    return native.build_native(root, guardian, **args, confirm=confirm)


@pytest.fixture
def compiler(monkeypatch):
    """Real host compiler on harmless test inputs; not evidence of isolation."""
    if not shutil.which("cc"):
        pytest.skip("C compiler unavailable")
    adapt_guest_compiler_fixture(monkeypatch)
    calls = []
    def execute(command, output_parent, check, deadline, *, artifact=False):
        check()
        calls.append(command)
        assert "--unshare-all" in command and "--clearenv" in command
        assert f"--fsize={16 * 1024**2 if artifact else 1024**2}" in command
        source = command[command.index("/workspace") - 1]
        output = command[command.index("/out") - 1]
        args = command[command.index("--") + 1:]
        args = [source + arg[len("/workspace"):] if arg.startswith("/workspace") else
                output + arg[len("/out"):] if arg.startswith("/out") else arg for arg in args]
        proc = subprocess.run(args, capture_output=True, text=True, timeout=20, umask=0o077)
        check()
        return {"exit_code": proc.returncode, "log": proc.stdout + proc.stderr}
    monkeypatch.setattr(native, "_execute_command", execute)
    return calls


def test_native_multifile_build_and_package(project, compiler):
    root, _, guardian, head, receipt = project
    scopes = []
    result = invoke(project, confirm=lambda scope: scopes.append(scope) or True)
    directory = root / "developer-builds/native"
    assert len(compiler) == 2
    assert scopes[0].startswith(f"native-build:fixture:{head}:")
    assert result["commit_sha"] == head and result["source_receipt_sha256"] == receipt
    assert result["inputs"] == {path: digest(data) for path, data in SOURCES.items()}
    assert result["installed"] is False and not guardian.approvals
    assert not (directory / "program").stat().st_mode & 0o111
    assert native.verify_native(directory, result["manifest_sha256"])["kind"] == "linux-c-portable"
    with tarfile.open(directory / "package.tar") as package:
        entries = package.getmembers()
        assert len(entries) == 1 and entries[0].name == "bin/program"
        assert entries[0].mode == 0o755
        assert package.extractfile(entries[0]).read() == (directory / "program").read_bytes()
    with pytest.raises(FileExistsError):
        invoke(project)


def test_confirmation_denied_before_compiler(project, compiler):
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(project, confirm=lambda scope: False)
    assert not compiler
    assert not (project[0] / "developer-builds").exists()


def test_wrong_head_denied_before_compiler(project, compiler):
    with pytest.raises(PermissionError, match="identity changed"):
        invoke(project, head="c"*40, confirm=lambda scope: pytest.fail("wrong head"))
    assert not compiler


def test_syntax_failure_never_publishes(profile, tmp_path, compiler):
    project = make_project(profile, tmp_path, {"main.c": b"int main( {\n"})
    with pytest.raises(ValueError, match="compilation failed"):
        invoke(project)
    assert not (project[0] / "developer-builds/native").exists()
    assert not list(project[0].parents[3].glob(".developer-native-*"))


@pytest.mark.parametrize("files", [{"helper.c": b"int x;\n"}, {"main.c": b"\0"},
                                   {"main.c": b"x"*(1024**2+1)},
                                   {"main.c": b"int main(void) {return 0;}\n", "bad.h": b""}])
def test_invalid_source_set_rejected(files):
    with pytest.raises(ValueError):
        native.compiler_argv(files)


def test_revocation_after_compilation_prevents_publication(project, compiler, monkeypatch):
    real = native._execute_command
    def revoke(*args, **kwargs):
        result = real(*args, **kwargs)
        if kwargs.get("artifact"):
            project[1].set_stopped(True)
        return result
    monkeypatch.setattr(native, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        invoke(project)
    assert not (project[0] / "developer-builds/native").exists()


@pytest.mark.parametrize("name", ["source.tar", "program", "package.tar", "build.log", "manifest.json"])
def test_tampered_artifacts_rejected(project, compiler, name):
    result = invoke(project)
    directory = project[0] / "developer-builds/native"
    (directory / name).write_bytes(b"changed")
    with pytest.raises((ValueError, PermissionError)):
        native.verify_native(directory, result["manifest_sha256"])


def test_executable_mode_change_rejected(project, compiler):
    result = invoke(project)
    directory = project[0] / "developer-builds/native"
    (directory / "program").chmod(0o700)
    with pytest.raises(ValueError, match="metadata mismatch"):
        native.verify_native(directory, result["manifest_sha256"])


def test_native_package_recovered(project, compiler):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root = project[0]
    result = invoke(project)
    state, manager = root.parents[1], root.parents[3]
    candidate = Candidate(state.name, "b"*40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    recovered = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    directory = recovered / "nexus/foundation/developer-builds/native"
    assert native.verify_native(directory, result["manifest_sha256"])["commit_sha"] == project[3]
    assert inventory(recovered) == (files, dirs)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native sandbox compiler acceptance required")
def test_real_native_c_build_in_bubblewrap(project):
    assert Path("/usr/bin/cc").exists(), "Native compiler must be installed for this gate"
    result = invoke(project)
    directory = project[0] / "developer-builds/native"
    assert native.verify_native(directory, result["manifest_sha256"])["installed"] is False
    assert not (directory / "program").stat().st_mode & 0o111
    print("NATIVE DEVELOPER C BUILD: PASS", flush=True)


def test_compiler_uses_canonical_trusted_driver(project, compiler):
    executable = native.compiler_executable()
    assert Path(executable).parent == Path("/usr/bin")
    assert Path(executable).resolve(strict=True) == Path(executable)
    result = invoke(project)
    assert compiler[0][-2:] == (executable, "--version")
    assert result["argv"][0] == executable
    assert compiler[1][compiler[1].index("--") + 1] == executable


@pytest.mark.parametrize("code,log", [(127, "prlimit: compiler not found\n"),
                                      (0, ""), (0, "x" * 4097)])
def test_compiler_version_failure_preserves_bounded_diagnostic(project, monkeypatch, code, log):
    calls = []
    def fail(command, *args, **kwargs):
        calls.append(command)
        return {"exit_code": code, "log": log}
    monkeypatch.setattr(native, "_execute_command", fail)
    with pytest.raises(ValueError, match="Native compiler identity unavailable") as error:
        invoke(project)
    message = str(error.value)
    assert f"exit={code}" in message
    assert repr(log[:1024]) in message
    assert len(message) < 1200
    assert len(calls) == 1
    assert not (project[0] / "developer-builds/native").exists()


def test_compiler_failure_escapes_control_characters():
    error = native.compiler_failure("Compiler failed", {"exit_code": 1, "log": "bad\x1b[31m\n"})
    assert "\x1b" not in str(error)
    assert r"\x1b" in str(error)


def test_version_probe_and_build_have_distinct_bounded_limits(project, compiler):
    invoke(project)
    assert "--fsize=1048576" in compiler[0]
    assert "--fsize=16777216" in compiler[1]
    assert "--fsize=16777216" not in compiler[0]


@pytest.mark.parametrize("artifact", [False, True])
def test_adapter_rejects_mismatched_file_limits_before_service(tmp_path, monkeypatch, artifact):
    from nexus import developer_sandbox as sandbox
    from nexus.developer_build import compiler_boundary
    source, output = tmp_path / "source", tmp_path / "output"
    source.mkdir(mode=0o700)
    output.mkdir(mode=0o700)
    command = (*compiler_boundary(source, output, artifact=not artifact),
               "/usr/bin/cc", "--version")
    monkeypatch.setattr(sandbox.subprocess, "run",
                        lambda *args, **kwargs: pytest.fail("service must not start"))
    with pytest.raises(ValueError, match="file size limits do not match"):
        sandbox._execute_command(command, tmp_path, lambda: None, 0, artifact=artifact)


@pytest.mark.parametrize("path,uid,mode",[
    ("/usr/bin/gcc",65534,stat.S_IFREG|0o755),
    ("/usr/bin/gcc",1000,stat.S_IFREG|0o755),
    ("/usr/bin/gcc",0,stat.S_IFREG|0o775),
    ("/usr/bin/gcc",0,stat.S_IFREG|0o644),
    ("/usr/bin/gcc",0,stat.S_IFDIR|0o755),
    ("/tmp/gcc",0,stat.S_IFREG|0o755),
    ("/usr/bin/ccache",0,stat.S_IFREG|0o755),
])
def test_compiler_identity_never_accepts_untrusted_metadata(path,uid,mode):
    with pytest.raises(ValueError,match="Unsupported native compiler target"):
        native.validate_compiler_target(Path(path),SimpleNamespace(st_mode=mode,st_uid=uid))


def test_compiler_identity_accepts_only_reviewed_driver_metadata():
    assert native.validate_compiler_target(Path("/usr/bin/gcc"),
        SimpleNamespace(st_mode=stat.S_IFREG|0o755,st_uid=0))=="/usr/bin/gcc"


@pytest.mark.parametrize("mapping,uid,overflow,expected",[
    ([(1000,0,1)],1000,65534,True),
    ([(1000,1000,1)],1000,65534,True),
    ([(0,1000,1)],0,65534,False),
    ([(1000,0,2)],1000,65534,False),
    ([(1000,0,1),(0,1001,1)],1000,65534,False),
    ([(65534,0,1)],65534,65534,False),
    ([(1001,0,1)],1000,65534,False),
])
def test_guest_uid_mapping_does_not_confuse_parent_and_host(mapping,uid,overflow,expected):
    assert single_guest_uid(mapping,uid,overflow) is expected


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_specific_approval_policy_remains_required(project, compiler, monkeypatch, replacement, phase):
    guardian = project[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(native.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == native.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(project, confirm=confirm)
    assert not (project[0] / "developer-builds/native").exists()
    assert not compiler
