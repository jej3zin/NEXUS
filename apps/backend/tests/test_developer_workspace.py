"""Real Git plumbing on disposable reviewed drafts, not the NEXUS checkout."""
import os
import subprocess
import tarfile

import pytest

from nexus import developer_workspace as workspace
from nexus.developer_import import IMPORT_ACTION, stage_import
from nexus.developer_patch import ACTION as PATCH_ACTION, digest, stage_patch
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_import import archive


@pytest.fixture
def draft(profile, tmp_path):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({IMPORT_ACTION, PATCH_ACTION, workspace.ACTION, workspace.REVIEW_ACTION, workspace.MERGE_ACTION})))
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
                          capture_output=True, check=True, umask=0o077,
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


@pytest.fixture
def review(draft):
    root, owner, guardian, original, receipt = draft
    base = invoke(draft)["commit_sha"]
    diff = (b"diff --git a/main.py b/main.py\n--- a/main.py\n+++ b/main.py\n"
            b"@@ -1 +1 @@\n-print('fixture')\n+print('reviewed')\n")
    stage_patch(root, guardian, "original", "edited", diff, receipt, digest(diff),
                confirm=lambda scope: True)
    reviewed = digest((root / "source-imports/edited/receipt.json").read_bytes())
    return root, owner, guardian, base, reviewed


def prepare(review, *, confirm=lambda scope: True, base=None, branch="review-code"):
    root, _, guardian, head, receipt = review
    return workspace.prepare_review(root, guardian, "fixture", "edited", "candidate",
                                    branch, base or head, receipt, confirm=confirm)


def test_review_branch_has_exact_parent_and_leaves_origin_intact(review):
    root, _, guardian, base, receipt = review
    scopes = []
    evidence = prepare(review, confirm=lambda scope: scopes.append(scope) or True)
    origin = root / "workspaces/fixture"
    target = root / "workspaces/candidate"
    assert scopes[0].startswith(f"workspace-review:fixture:candidate:review-code:{base}:edited:{receipt}:")
    assert evidence["base_sha"] == base
    assert git(target, "symbolic-ref", "HEAD").strip() == b"refs/heads/review-code"
    assert git(target, "rev-parse", "refs/heads/main").strip().decode() == base
    assert git(target, "rev-parse", "HEAD^").strip().decode() == base
    assert git(target, "rev-parse", "HEAD").strip().decode() == evidence["commit_sha"]
    assert git(target, "show", "HEAD:main.py") == b"print('reviewed')\n"
    assert git(target, "show", "main:main.py") == b"print('fixture')\n"
    assert git(origin, "rev-parse", "HEAD").strip().decode() == base
    assert git(origin, "branch", "--list").strip() == b"* main"
    assert git(target, "status", "--porcelain") == b""
    assert not guardian.approvals


def test_review_refuses_stale_parent(review):
    with pytest.raises(PermissionError, match="identity changed"):
        prepare(review, base="c"*40, confirm=lambda scope: pytest.fail("stale parent"))


def test_review_refuses_invalid_branch(review):
    with pytest.raises(ValueError, match="identity"):
        prepare(review, branch="main", confirm=lambda scope: pytest.fail("invalid branch"))


def test_review_revocation_keeps_origin(review):
    root, owner, _, base, _ = review
    def revoke(scope):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        prepare(review, confirm=revoke)
    assert not (root / "workspaces/candidate").exists()
    assert git(root / "workspaces/fixture", "rev-parse", "HEAD").strip().decode() == base


def test_review_rejects_alternate_object_store(review):
    root, _, _, _, _ = review
    path = root / "workspaces/fixture/.git/objects/info/alternates"
    path.write_text("/outside\n")
    path.chmod(0o600)
    with pytest.raises(ValueError, match="metadata"):
        prepare(review, confirm=lambda scope: pytest.fail("external object store"))


def test_review_recovery_preserves_both_branches(review):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root, _, _, base, _ = review
    result = prepare(review)
    state = root.parents[1]
    manager = root.parents[3]
    candidate = Candidate(state.name, "b" * 40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    target = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    restored = target / "nexus/foundation/workspaces/candidate"
    assert git(restored, "rev-parse", "main").strip().decode() == base
    assert git(restored, "rev-parse", "review-code").strip().decode() == result["commit_sha"]
    assert git(restored, "show", "HEAD:main.py") == b"print('reviewed')\n"
    assert inventory(target) == (files, dirs)


@pytest.mark.parametrize("corruption", ["invalid", "wrong_identity", "oversized"])
def test_review_rejects_invalid_loose_object_before_confirmation(review, corruption):
    import zlib
    root, _, _, base, _ = review
    path = root / "workspaces/fixture/.git/objects" / base[:2] / base[2:]
    path.chmod(0o600)
    if corruption == "invalid":
        path.write_bytes(b"not zlib")
    elif corruption == "wrong_identity":
        path.write_bytes(zlib.compress(b"blob 1\0x"))
    else:
        path.write_bytes(zlib.compress(b"x" * (2 * 1024**2 + 1)))
    with pytest.raises(ValueError):
        prepare(review, confirm=lambda scope: pytest.fail("invalid object"))
    assert not (root / "workspaces/candidate").exists()


@pytest.fixture
def approved_candidate(review):
    evidence = prepare(review)
    return (*review, evidence["commit_sha"])


def merge(candidate, *, confirm=lambda scope: True, base=None, head=None,
          target="merged", source="edited", receipt=None):
    root, _, guardian, original, reviewed, child = candidate
    return workspace.merge_review(root, guardian, "candidate", source, target, "review-code",
                                  base or original, head or child, receipt or reviewed, confirm=confirm)


def test_merge_preserves_exact_commit_and_both_inputs(approved_candidate):
    import json
    root, _, guardian, base, reviewed, child = approved_candidate
    scopes = []
    result = merge(approved_candidate, confirm=lambda scope: scopes.append(scope) or True)
    target = root / "workspaces/merged"
    candidate = root / "workspaces/candidate"
    origin = root / "workspaces/fixture"
    assert scopes[0].startswith(f"workspace-merge:candidate:merged:review-code:{base}:{child}:edited:{reviewed}:")
    assert result["kind"] == "fast-forward"
    assert result["commit_sha"] == result["head_sha"] == child
    assert git(target, "symbolic-ref", "HEAD").strip() == b"refs/heads/main"
    assert git(target, "rev-parse", "main").strip().decode() == child
    assert git(target, "rev-parse", "review-code").strip().decode() == child
    assert git(target, "rev-list", "--count", "HEAD").strip() == b"2"
    assert git(target, "show", "HEAD:main.py") == b"print('reviewed')\n"
    assert git(target, "status", "--porcelain") == b""
    assert git(candidate, "rev-parse", "main").strip().decode() == base
    assert git(candidate, "rev-parse", "HEAD").strip().decode() == child
    assert git(origin, "rev-parse", "HEAD").strip().decode() == base
    receipt = json.loads((target / ".git/nexus-merge.json").read_text())
    assert receipt["head_sha"] == child and receipt["source_receipt_sha256"] == reviewed
    assert not guardian.approvals
    with pytest.raises(FileExistsError):
        merge(approved_candidate)


@pytest.mark.parametrize("which", ["base", "head"])
def test_merge_refuses_stale_refs_before_confirmation(approved_candidate, which):
    root = approved_candidate[0]
    with pytest.raises(PermissionError, match="identity changed"):
        merge(approved_candidate, **{which: "c"*40},
              confirm=lambda scope: pytest.fail("stale refs"))
    assert not (root / "workspaces/merged").exists()


def test_merge_requires_fresh_confirmation(approved_candidate):
    root = approved_candidate[0]
    with pytest.raises(PermissionError, match="confirmation"):
        merge(approved_candidate, confirm=lambda scope: False)
    assert not (root / "workspaces/merged").exists()


def test_merge_revocation_during_confirmation(approved_candidate):
    root, owner, _, _, _, _ = approved_candidate
    def revoke(scope):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        merge(approved_candidate, confirm=revoke)
    assert not (root / "workspaces/merged").exists()


def test_merge_wrong_tree_is_never_published(approved_candidate):
    root = approved_candidate[0]
    receipt = digest((root / "source-imports/original/receipt.json").read_bytes())
    with pytest.raises(ValueError, match="exact changed child"):
        merge(approved_candidate, source="original", receipt=receipt)
    assert not (root / "workspaces/merged").exists()
    assert not list(root.parents[3].glob(".developer-merge-*"))


def test_merge_rejects_non_child_commit(approved_candidate):
    root, _, _, base, _, child = approved_candidate
    # Construct a third commit with the reviewed tree but no parent.
    candidate = root / "workspaces/candidate"
    tree = git(candidate, "rev-parse", child + "^{tree}").strip().decode()
    result = subprocess.run(["/usr/bin/git", "-C", str(candidate),
                             "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                             "commit-tree", tree, "-m", "Unrelated"],
                            capture_output=True, check=True, umask=0o077)
    unrelated = result.stdout.strip().decode()
    git(candidate, "update-ref", "refs/heads/review-code", unrelated, child)
    with pytest.raises(ValueError, match="exact changed child"):
        merge(approved_candidate, head=unrelated)
    assert not (root / "workspaces/merged").exists()


def test_merge_revoked_after_preparation(approved_candidate, monkeypatch):
    root, owner, _, _, _, _ = approved_candidate
    real = workspace.build_workspace
    def revoke(*args, **kwargs):
        evidence = real(*args, **kwargs)
        owner.set_stopped(True)
        return evidence
    monkeypatch.setattr(workspace, "build_workspace", revoke)
    with pytest.raises(PermissionError):
        merge(approved_candidate)
    assert not (root / "workspaces/merged").exists()
    assert not list(root.parents[3].glob(".developer-merge-*"))


def test_merge_survives_managed_backup(approved_candidate):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root, _, _, base, _, child = approved_candidate
    merge(approved_candidate)
    state, manager = root.parents[1], root.parents[3]
    candidate = Candidate(state.name, "b"*40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    target = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    workspaces = target / "nexus/foundation/workspaces"
    assert git(workspaces / "merged", "rev-parse", "HEAD").strip().decode() == child
    assert git(workspaces / "candidate", "rev-parse", "main").strip().decode() == base
    assert git(workspaces / "fixture", "rev-parse", "HEAD").strip().decode() == base
    assert (workspaces / "merged/.git/nexus-merge.json").is_file()
    assert inventory(target) == (files, dirs)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_workspace_specific_policy_required(draft, monkeypatch, replacement, phase):
    root, _, guardian, *_ = draft
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(workspace.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(name, **kwargs):
            require(name, **kwargs)
            if name == workspace.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(draft, confirm=confirm)
    assert not (root / "workspaces/fixture").exists()


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_review_branch_specific_policy_required(review, monkeypatch, replacement, phase):
    root, _, guardian, *_ = review
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(workspace.REVIEW_ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(name, **kwargs):
            require(name, **kwargs)
            if name == workspace.REVIEW_ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        prepare(review, confirm=confirm)
    assert not (root / "workspaces/candidate").exists()
    assert git(root / "workspaces/fixture", "rev-parse", "HEAD").strip().decode() == review[3]


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_merge_specific_policy_required(approved_candidate, monkeypatch, replacement, phase):
    root, _, guardian, *_ = approved_candidate
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(workspace.MERGE_ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(name, **kwargs):
            require(name, **kwargs)
            if name == workspace.MERGE_ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        merge(approved_candidate, confirm=confirm)
    assert not (root / "workspaces/merged").exists()
    assert git(root / "workspaces/fixture", "rev-parse", "HEAD").strip().decode() == approved_candidate[3]
    assert git(root / "workspaces/candidate", "rev-parse", "HEAD").strip().decode() == approved_candidate[5]
