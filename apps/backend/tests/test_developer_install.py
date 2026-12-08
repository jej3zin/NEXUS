"""Private installation and retirement of reviewed native build bytes."""
import os

import pytest

from nexus import developer_install as install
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
        approval_required=frozenset({install.INSTALL_ACTION, install.REMOVE_ACTION})))
    return root, owner, guardian, head, result["manifest_sha256"]


@pytest.fixture
def built(profile, tmp_path, compiler):
    return make_build(profile, tmp_path)


def invoke(built, *, confirm=lambda scope: True, expected=None):
    root, _, guardian, _, manifest = built
    return install.install_native(root, guardian, "native", expected or manifest,
                                  "sample", confirm=confirm)


def remove(built, result, *, confirm=lambda scope: True):
    return install.uninstall_native(built[0], built[2], "sample", result["receipt_sha256"],
                                    confirm=confirm)


def test_install_and_retire_exact_bytes(built):
    root, _, guardian, head, manifest = built
    scopes = []
    result = invoke(built, confirm=lambda scope: scopes.append(scope) or True)
    target = root / "developer-installed/sample"
    original = root / "developer-builds/native/program"
    assert result["state"] == "installed-inactive"
    assert result["activation"] == "not-authorized"
    assert result["commit_sha"] == head
    assert scopes[0].startswith(f"install-native:native:{manifest}:{head}:")
    assert (target / "program").read_bytes() == original.read_bytes()
    assert not (target / "program").stat().st_mode & 0o111
    assert install.verify_installed(target, result["receipt_sha256"])["name"] == "sample"
    with pytest.raises(FileExistsError):
        invoke(built)
    removed = remove(built, result, confirm=lambda scope: scopes.append(scope) or True)
    retired = root / "developer-retired" / removed["retirement"]
    assert removed["state"] == "retired"
    assert scopes[-1] == f"uninstall-native:sample:{result['receipt_sha256']}:{head}"
    assert not target.exists()
    assert install.verify_installed(retired, result["receipt_sha256"])["commit_sha"] == head
    assert original.read_bytes() == (retired / "program").read_bytes()
    assert not guardian.approvals


def test_install_refusal_leaves_no_registration(built):
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(built, confirm=lambda scope: False)
    assert not (built[0] / "developer-installed").exists()


def test_wrong_manifest_rejected_before_confirmation(built):
    with pytest.raises(PermissionError, match="manifest digest mismatch"):
        invoke(built, expected="0"*64, confirm=lambda scope: pytest.fail("wrong manifest"))
    assert not (built[0] / "developer-installed").exists()


def test_tampered_build_rejected_before_confirmation(built):
    (built[0] / "developer-builds/native/program").write_bytes(b"changed")
    with pytest.raises(ValueError, match="manifest mismatch"):
        invoke(built, confirm=lambda scope: pytest.fail("tampered build"))


@pytest.mark.parametrize("operation", ["install", "remove"])
def test_revoked_confirmation_does_not_publish(built, operation):
    result = invoke(built) if operation == "remove" else None
    def revoke(scope):
        built[1].set_stopped(True)
        built[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        if operation == "install":
            invoke(built, confirm=revoke)
        else:
            remove(built, result, confirm=revoke)
    assert (built[0] / "developer-installed/sample").exists() == (operation == "remove")
    assert not (built[0] / "developer-retired").exists()


def test_install_rejects_symlink_registry(built):
    root = built[0]
    (root / "developer-installed").symlink_to(root / "developer-builds", target_is_directory=True)
    with pytest.raises((ValueError, PermissionError)):
        invoke(built)
    assert not (root / "developer-builds/sample").exists()


def test_remove_refusal_preserves_installation(built):
    result = invoke(built)
    with pytest.raises(PermissionError, match="confirmation"):
        remove(built, result, confirm=lambda scope: False)
    assert (built[0] / "developer-installed/sample/program").is_file()


@pytest.mark.parametrize("tamper", ["unknown", "program", "receipt", "mode"])
def test_removal_refuses_changed_installation(built, tamper):
    result = invoke(built)
    target = built[0] / "developer-installed/sample"
    if tamper == "unknown":
        (target / "notes").write_text("keep")
    elif tamper == "program":
        (target / "program").write_bytes(b"changed")
    elif tamper == "receipt":
        (target / "receipt.json").write_bytes(b"changed")
    else:
        (target / "program").chmod(0o700)
    with pytest.raises((ValueError, PermissionError)):
        remove(built, result, confirm=lambda scope: pytest.fail("changed installation"))
    assert target.exists()
    if tamper == "unknown":
        assert (target / "notes").read_text() == "keep"


def test_retirement_collision_preserves_both_copies(built):
    first = invoke(built)
    removed = remove(built, first)
    second = invoke(built)
    assert first["receipt_sha256"] == second["receipt_sha256"]
    with pytest.raises(FileExistsError, match="Retirement destination"):
        remove(built, second)
    root = built[0]
    assert (root / "developer-installed/sample/program").is_file()
    assert (root / "developer-retired" / removed["retirement"] / "program").is_file()


def test_backup_preserves_inactive_and_retired_programs(built):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root = built[0]
    first = invoke(built)
    removed = remove(built, first)
    second = invoke(built)
    state, manager = root.parents[1], root.parents[3]
    candidate = Candidate(state.name, "b"*40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    recovered = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    foundation = recovered / "nexus/foundation"
    for directory in (foundation / "developer-installed/sample",
                      foundation / "developer-retired" / removed["retirement"]):
        assert install.verify_installed(directory, second["receipt_sha256"])["commit_sha"] == built[3]
        assert not (directory / "program").stat().st_mode & 0o111
    assert inventory(recovered) == (files, dirs)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native compiler and private install acceptance")
def test_real_native_private_install_and_retirement(profile, tmp_path):
    built = make_build(profile, tmp_path)
    result = invoke(built)
    removed = remove(built, result)
    assert removed["state"] == "retired"
    root = built[0]
    assert not (root / "developer-installed/sample").exists()
    retired = root / "developer-retired" / removed["retirement"]
    assert install.verify_installed(retired, result["receipt_sha256"])["activation"] == "not-authorized"
    print("NATIVE DEVELOPER PRIVATE INSTALL: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_specific_approval_policy_remains_required(built, monkeypatch, replacement, phase):
    guardian = built[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(install.INSTALL_ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == install.INSTALL_ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(built, confirm=confirm)
    assert not (built[0] / "developer-installed/sample").exists()


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_retirement_specific_approval_policy_remains_required(built, monkeypatch, replacement, phase):
    result = invoke(built)
    guardian = built[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(install.REMOVE_ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == install.REMOVE_ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        remove(built, result, confirm=confirm)
    target = built[0] / "developer-installed/sample"
    assert install.verify_installed(target, result["receipt_sha256"])["name"] == "sample"
    assert not (built[0] / "developer-retired" / ("sample-" + result["receipt_sha256"])).exists()
