"""Arch export acceptance; query-only package manager and real native gate."""
import gzip
import io
import os
from pathlib import Path
import subprocess
import tarfile

import pytest

from nexus import developer_arch_package as arch
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_native_build import compiler, make_project, invoke as build_native


def make_build(profile, tmp_path):
    project = make_project(profile, tmp_path)
    result = build_native(project)
    root, owner, _, head, _ = project
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({arch.ACTION})))
    return root, owner, guardian, head, result["manifest_sha256"]


@pytest.fixture
def built(profile, tmp_path, compiler):
    return make_build(profile, tmp_path)


def invoke(built, *, confirm=lambda scope: True, expected=None):
    root, _, guardian, _, manifest = built
    return arch.create_package(root, guardian, "native", expected or manifest,
                               "arch", confirm=confirm)


@pytest.fixture
def packer(built, monkeypatch):
    """Real zstd on harmless fixture; simulated pacman query, no isolation claim."""
    assert Path("/usr/bin/zstd").exists(), "zstd is required"
    calls = []
    def execute(command, parent, check, deadline, *, artifact=False):
        check()
        calls.append(command)
        assert "--unshare-all" in command and "--clearenv" in command
        assert f"--fsize={16 * 1024**2 if artifact else 1024**2}" in command
        source = command[command.index("/workspace") - 1]
        output = command[command.index("/out") - 1]
        argv = command[command.index("--") + 1:]
        if argv[0] == "/usr/bin/pacman":
            assert not artifact and "-Qp" in argv
            assert "--config" in argv and "/dev/null" in argv
            assert "--dbpath" in argv and "/tmp" in argv
            name, version, filename = arch.package_identity("fixture", built[3])
            assert argv[-1] == "/workspace/" + filename
            return {"exit_code": 0, "log": f"{name} {version}\n"}
        assert artifact and argv[0] == "/usr/bin/zstd"
        args = [source + a[len("/workspace"):] if a.startswith("/workspace") else
                output + a[len("/out"):] if a.startswith("/out") else a for a in argv]
        proc = subprocess.run(args, capture_output=True, text=True, timeout=20, umask=0o077)
        check()
        return {"exit_code": proc.returncode, "log": proc.stdout + proc.stderr}
    monkeypatch.setattr(arch, "_execute_command", execute)
    return calls


def test_arch_identity_is_safe_and_distinct():
    head = "a"*40
    assert arch.package_identity("Sample", head) != arch.package_identity("sample", head)
    assert arch.package_identity("Sample", head)[2].endswith(".pkg.tar.zst")
    with pytest.raises(ValueError):
        arch.package_identity("../escape", head)


def test_package_layout_matches_native_binary(built):
    root, _, _, head, _ = built
    binary = (root / "developer-builds/native/program").read_bytes()
    name, version, _ = arch.package_identity("fixture", head)
    raw = arch.package_tar("fixture", head, binary)
    assert raw == arch.package_tar("fixture", head, binary)
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        assert set(tar.getnames()) == {".PKGINFO", ".MTREE", "usr", "usr/bin", "usr/bin/" + name}
        assert tar.getmember("usr/bin/" + name).mode == 0o755
        assert tar.extractfile("usr/bin/" + name).read() == binary
        metadata = tar.extractfile(".PKGINFO").read().decode()
        assert f"pkgname = {name}\n" in metadata
        assert f"pkgver = {version}\n" in metadata
        assert "xdata = pkgtype=pkg\n" in metadata
        mtree = gzip.decompress(tar.extractfile(".MTREE").read()).decode()
        assert digest(binary) in mtree
        assert all(member.uid == member.gid == 0 for member in tar.getmembers())


def test_export_roundtrip_and_no_overwrite(built, packer):
    root, _, guardian, head, manifest = built
    scopes = []
    result = invoke(built, confirm=lambda scope: scopes.append(scope) or True)
    directory = root / "developer-exports/arch"
    assert len(packer) == 3
    assert scopes[0].startswith(f"arch-package:native:{manifest}:{head}:arch:")
    assert result["installed"] is False and result["signature"] == "unsigned"
    assert arch.verify_package(directory, result["receipt_sha256"])["commit_sha"] == head
    assert not guardian.approvals
    assert not (root / "developer-builds/native/program").stat().st_mode & 0o111
    with pytest.raises(FileExistsError):
        invoke(built)


def test_confirmation_denied_before_packaging(built, packer):
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(built, confirm=lambda scope: False)
    assert not packer


def test_wrong_build_manifest_denied(built, packer):
    with pytest.raises(PermissionError, match="manifest digest mismatch"):
        invoke(built, expected="0"*64, confirm=lambda scope: pytest.fail("wrong manifest"))
    assert not packer


def test_native_binary_tampering_denied(built, packer):
    (built[0] / "developer-builds/native/program").write_bytes(b"changed")
    with pytest.raises(ValueError, match="manifest mismatch"):
        invoke(built, confirm=lambda scope: pytest.fail("tampered build"))
    assert not packer


def test_revocation_after_compression_blocks_export(built, packer, monkeypatch):
    real = arch._execute_command
    def revoke(*args, **kwargs):
        result = real(*args, **kwargs)
        built[1].set_stopped(True)
        return result
    monkeypatch.setattr(arch, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        invoke(built)
    assert not (built[0] / "developer-exports/arch").exists()


def test_wrong_pacman_identity_blocks_export(built, packer, monkeypatch):
    real = arch._execute_command
    def wrong(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "/usr/bin/pacman" in command:
            result["log"] = "wrong 1-1\n"
        return result
    monkeypatch.setattr(arch, "_execute_command", wrong)
    with pytest.raises(ValueError, match="Pacman package identity mismatch"):
        invoke(built)
    assert not (built[0] / "developer-exports/arch").exists()


@pytest.mark.parametrize("target", ["receipt", "package"])
def test_export_tampering_denied(built, packer, target):
    result = invoke(built)
    directory = built[0] / "developer-exports/arch"
    path = directory / ("receipt.json" if target == "receipt" else result["filename"])
    path.write_bytes(b"changed")
    with pytest.raises((ValueError, PermissionError)):
        arch.verify_package(directory, result["receipt_sha256"])


def test_export_recovered_with_exact_hash(built, packer):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root = built[0]
    result = invoke(built)
    state, manager = root.parents[1], root.parents[3]
    candidate = Candidate(state.name, "b"*40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    restored = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    directory = restored / "nexus/foundation/developer-exports/arch"
    assert arch.verify_package(directory, result["receipt_sha256"])["package"] == result["package"]
    assert inventory(restored) == (files, dirs)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit real Arch sandbox query gate required")
def test_real_arch_package_zstd_and_pacman(profile, tmp_path):
    assert Path("/usr/bin/zstd").exists() and Path("/usr/bin/pacman").exists()
    built = make_build(profile, tmp_path)
    result = invoke(built)
    assert result["pacman_query"] == f"{result['name']} {result['pkgver']}"
    assert result["installed"] is False
    print("NATIVE DEVELOPER ARCH PACKAGE: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_specific_approval_policy_remains_required(built, packer, monkeypatch, replacement, phase):
    guardian = built[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(arch.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == arch.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(built, confirm=confirm)
    assert not (built[0] / "developer-builds/arch").exists()
    assert not packer
