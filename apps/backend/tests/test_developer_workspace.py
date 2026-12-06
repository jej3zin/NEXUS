"""Real Git plumbing on disposable reviewed drafts, not the NEXUS checkout."""
import os
import subprocess
import tarfile

import pytest

from nexus import developer_workspace as workspace
from nexus.developer_import import IMPORT_ACTION, stage_import
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_import import archive


@pytest.fixture
def draft(profile, tmp_path):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({IMPORT_ACTION, workspace.ACTION})))
    source = tmp_path / "source.tar"
    sha = archive(source, [("main.py", tarfile.REGTYPE, b"print('fixture')\n"),
                           ("data.bin", tarfile.REGTYPE, b"\x00\xff"),
                           ("empty", tarfile.DIRTYPE, b"")])
    stage_import(root, guardian, "original", source, sha, confirm=lambda scope: True)
    original = root / "source-imports/original"
    return root, owner, guardian, original, digest((original / "receipt.json").read_bytes())


def invoke(draft, *, confirm=lambda scope: True, name="fixture"):
    root, _, guardian, _, receipt = draft
    return workspace.promote_draft(root, guardian, "original", name, receipt, confirm=confirm)


def git(work, *args):
    return subprocess.run(["/usr/bin/git", "-C", str(work), *args],
                          capture_output=True, check=True,
                          env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent",
                               "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}).stdout


def test_real_git_commit_matches_exact_reviewed_bytes(draft):
    root, _, guardian, original, receipt = draft
    scopes = []
    result = invoke(draft, confirm=lambda scope: scopes.append(scope) or True)
    work = root / "workspaces/fixture"
    assert scopes[0].startswith(f"workspace-create:original:fixture:{receipt}:")
    assert result["commit_sha"] == git(work, "rev-parse", "HEAD").decode().strip()
    assert result["tree_sha"] == git(work, "rev-parse", "HEAD^{tree}").decode().strip()
    assert git(work, "symbolic-ref", "HEAD").strip() == b"refs/heads/main"
    assert git(work, "show", "HEAD:main.py") == b"print('fixture')\n"
    assert git(work, "show", "HEAD:data.bin") == b"\x00\xff"
    assert receipt.encode() in git(work, "log", "-1", "--format=%B")
    assert git(work, "remote") == b""
    assert git(work, "status", "--porcelain", "--untracked-files=all") == b""
    assert (work / "empty").is_dir()
    assert not (original / "source/.git").exists()
    assert not guardian.approvals
    with pytest.raises(FileExistsError):
        invoke(draft)


def test_refused_confirmation_creates_no_workspace(draft):
    root, _, _, _, _ = draft
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(draft, confirm=lambda scope: False)
    assert not (root / "workspaces").exists()


def test_revocation_during_confirmation_creates_no_workspace(draft):
    root, owner, _, _, _ = draft
    def revoke(scope):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        invoke(draft, confirm=revoke)
    assert not (root / "workspaces").exists()


def test_tampered_draft_never_confirms(draft):
    root, _, _, original, _ = draft
    (original / "source/main.py").write_bytes(b"changed\n")
    with pytest.raises(PermissionError):
        invoke(draft, confirm=lambda scope: pytest.fail("tampered draft"))
    assert not (root / "workspaces").exists()


def test_revocation_after_git_preparation_prevents_publication(draft, monkeypatch):
    root, owner, _, _, _ = draft
    real = workspace.build_workspace
    def revoke(*args):
        result = real(*args)
        owner.set_stopped(True)
        return result
    monkeypatch.setattr(workspace, "build_workspace", revoke)
    with pytest.raises(PermissionError):
        invoke(draft)
    assert not (root / "workspaces/fixture").exists()
    assert not list(root.parents[3].glob(".developer-workspace-*"))


@pytest.mark.parametrize("name", [".gitattributes", ".gitmodules"])
def test_repository_control_files_rejected(tmp_path, name):
    target = tmp_path / "stage"
    target.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="separate review"):
        workspace.build_workspace(target, {name: b"content\n"}, (), "source",
                                  "a" * 64, "b" * 64, lambda: None)
    assert not list(target.iterdir())


def test_workspace_survives_backup_and_recovery(draft):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root, _, _, _, _ = draft
    result = invoke(draft)
    state = root.parents[1]
    manager = root.parents[3]
    candidate = Candidate(state.name, "b" * 40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    target = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    restored = target / "nexus/foundation/workspaces/fixture"
    assert inventory(target) == (files, dirs)
    assert git(restored, "rev-parse", "HEAD").decode().strip() == result["commit_sha"]
    assert git(restored, "show", "HEAD:data.bin") == b"\x00\xff"
    assert git(restored, "status", "--porcelain") == b""
    assert git(root / "workspaces/fixture", "rev-parse", "HEAD") == git(restored, "rev-parse", "HEAD")


def test_workspace_capacity_rejection_preserves_draft(draft, monkeypatch):
    root, _, _, original, _ = draft
    import nexus.local_update_state as state
    monkeypatch.setattr(state, "MAX_STATE_FILES", 20)
    with pytest.raises(ValueError, match="inventory limit"):
        invoke(draft)
    assert not (root / "workspaces/fixture").exists()
    assert (original / "source/main.py").read_bytes() == b"print('fixture')\n"
    assert not list(root.parents[3].glob(".developer-workspace-*"))
