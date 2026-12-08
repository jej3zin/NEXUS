"""Three-way draft reconciliation with real managed admission and backup."""
import json
import tarfile

import pytest

from nexus import developer_conflicts as conflicts
from nexus.developer_import import IMPORT_ACTION, stage_import
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_import import archive

NAMES = ("base", "ours", "theirs")


@pytest.fixture
def drafts(profile, tmp_path):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({IMPORT_ACTION, conflicts.ACTION})))
    common = {"main.py": b"base\n", "unchanged": b"same\n", "delete.txt": b"old\n"}
    versions = (common, {**common, "main.py": b"ours\n", "ours.txt": b"ours\n"},
                {"main.py": b"theirs\n", "unchanged": b"same\n", "theirs.txt": b"theirs\n"})
    receipts = []
    for name, files in zip(NAMES, versions):
        path = tmp_path / (name + ".tar")
        sha = archive(path, [(key, tarfile.REGTYPE, value) for key, value in files.items()]
                      + [("empty", tarfile.DIRTYPE, b"")])
        stage_import(root, guardian, name, path, sha, confirm=lambda scope: True)
        receipts.append(digest((root / "source-imports" / name / "receipt.json").read_bytes()))
    return root, owner, guardian, tuple(receipts)


def preview(drafts):
    root, _, guardian, receipts = drafts
    return conflicts.preview_conflicts(root, guardian, NAMES, receipts)


def resolve(drafts, choices, *, identity=None, confirm=lambda scope: True):
    root, _, guardian, receipts = drafts
    identity = identity or preview(drafts)["identity"]
    return conflicts.resolve_conflicts(root, guardian, NAMES, receipts, "resolved",
                                       identity, choices, confirm=confirm)


def test_preview_and_resolution_preserve_independent_changes(drafts):
    root, _, guardian, receipts = drafts
    view = preview(drafts)
    assert view["conflicts"] == [{"path": "main.py", "base": "base\n",
                                  "ours": "ours\n", "theirs": "theirs\n"}]
    choices = {"main.py": "combined\n"}
    scopes = []
    result = resolve(drafts, choices, confirm=lambda scope: scopes.append(scope) or True)
    assert scopes == [f"source-resolve:resolved:{view['identity']}:{conflicts.canonical_digest(choices)}"]
    target = root / "source-imports/resolved"
    assert result["executable"] is False
    assert result["parent_receipts"] == list(receipts)
    assert result == json.loads((target / "receipt.json").read_text())
    assert json.loads((target / "resolution.json").read_text()) == choices
    for name, raw in {"main.py": b"combined\n", "unchanged": b"same\n",
                      "ours.txt": b"ours\n", "theirs.txt": b"theirs\n"}.items():
        assert (target / "source" / name).read_bytes() == raw
    assert not (target / "source/delete.txt").exists()
    assert (target / "source/empty").is_dir()
    for name in NAMES:
        assert (root / "source-imports" / name / "source/main.py").read_bytes() == name.encode() + b"\n"
    assert not guardian.approvals


@pytest.mark.parametrize("choices", [{}, {"main.py": "ok\n", "extra": "x\n"},
                                    {"main.py": "no final newline"}, {"main.py": 3}])
def test_incomplete_or_invalid_resolution_never_confirms(drafts, choices):
    with pytest.raises(ValueError):
        resolve(drafts, choices, confirm=lambda scope: pytest.fail("invalid resolution"))
    assert not (drafts[0] / "source-imports/resolved").exists()


def test_explicit_delete_of_conflicted_file(drafts):
    resolve(drafts, {"main.py": None})
    assert not (drafts[0] / "source-imports/resolved/source/main.py").exists()
    assert (drafts[0] / "source-imports/ours/source/main.py").exists()


def test_stale_preview_denied(drafts):
    with pytest.raises(PermissionError, match="preview changed"):
        resolve(drafts, {"main.py": "ok\n"}, identity="0"*64,
                confirm=lambda scope: pytest.fail("stale preview"))


def test_revocation_during_confirmation(drafts):
    root, owner, _, _ = drafts
    def revoke(scope):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        resolve(drafts, {"main.py": "ok\n"}, confirm=revoke)
    assert not (root / "source-imports/resolved").exists()


def test_source_change_during_confirmation(drafts):
    root = drafts[0]
    def alter(scope):
        (root / "source-imports/ours/source/main.py").write_bytes(b"changed\n")
        return True
    with pytest.raises(PermissionError):
        resolve(drafts, {"main.py": "ok\n"}, confirm=alter)
    assert not (root / "source-imports/resolved").exists()
    assert not list(root.parents[3].glob(".developer-resolve-*"))


def test_binary_conflict_denied():
    inputs = (({"a": b"\0"}, ()), ({"a": b"\1"}, ()), ({"a": b"\2"}, ()))
    with pytest.raises(ValueError):
        conflicts.reconcile(inputs, lambda: None)


def test_resolution_backup_recovers_all_sources(drafts):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root = drafts[0]
    resolve(drafts, {"main.py": "combined\n"})
    state, manager = root.parents[1], root.parents[3]
    candidate = Candidate(state.name, "b"*40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    restored = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    sources = restored / "nexus/foundation/source-imports"
    for name in NAMES:
        assert (sources / name / "source/main.py").read_bytes() == name.encode() + b"\n"
    assert (sources / "resolved/source/main.py").read_bytes() == b"combined\n"
    assert inventory(restored) == (files, dirs)


@pytest.fixture
def divergent(drafts):
    from nexus import developer_workspace as ws
    root, owner, _, receipts = drafts
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({ws.ACTION, ws.REVIEW_ACTION, ws.DIVERGENT_ACTION})))
    resolve(drafts, {"main.py": "combined\n"})
    base = ws.promote_draft(root, guardian, "base", "origin", receipts[0],
                            confirm=lambda scope: True)["commit_sha"]
    heads = tuple(ws.prepare_review(root, guardian, "origin", name, name + "-review",
                                   "review-" + name, base, receipt,
                                   confirm=lambda scope: True)["commit_sha"]
                  for name, receipt in zip(NAMES[1:], receipts[1:]))
    resolved_sha = digest((root / "source-imports/resolved/receipt.json").read_bytes())
    return root, owner, guardian, base, heads, receipts, resolved_sha


def merge_divergent(fixture, *, confirm=lambda scope: True, **overrides):
    from nexus import developer_workspace as ws
    root, _, guardian, base, heads, receipts, resolved_sha = fixture
    args = dict(review_names=("ours-review", "theirs-review"),
                review_branches=("review-ours", "review-theirs"),
                base=base, heads=heads, source_names=NAMES, source_receipts=receipts,
                resolved_name="resolved", resolved_sha=resolved_sha, target_name="combined")
    args.update(overrides)
    return ws.merge_divergent(root, guardian, **args, confirm=confirm)


def test_real_two_parent_merge_preserves_both_histories(divergent):
    from test_developer_workspace import git
    root, _, guardian, base, heads, _, resolved_sha = divergent
    scopes = []
    result = merge_divergent(divergent, confirm=lambda scope: scopes.append(scope) or True)
    target = root / "workspaces/combined"
    assert result["kind"] == "two-parent"
    assert scopes == [result["approval_scope"]]
    assert scopes[0].startswith("workspace-merge-divergent:")
    assert git(target, "rev-list", "--parents", "-n", "1", "HEAD").decode().split() == [
        result["commit_sha"], *heads]
    assert git(target, "merge-base", *heads).strip().decode() == base
    assert git(target, "show", "HEAD:main.py") == b"combined\n"
    assert git(target, "show", "HEAD:ours.txt") == b"ours\n"
    assert git(target, "show", "HEAD:theirs.txt") == b"theirs\n"
    assert git(target, "status", "--porcelain") == b""
    assert not (target / "delete.txt").exists()
    assert (target / "empty").is_dir()
    assert result["resolved_sha256"] == resolved_sha
    receipt = json.loads((target / ".git/nexus-merge.json").read_text())
    assert receipt["heads"] == list(heads) and receipt["base"] == base
    assert receipt["tree_sha"] == result["tree_sha"]
    for name, child in zip(NAMES[1:], heads):
        work = root / "workspaces" / (name + "-review")
        assert git(work, "rev-parse", "main").strip().decode() == base
        assert git(work, "rev-parse", "HEAD").strip().decode() == child
    assert git(root / "workspaces/origin", "rev-parse", "HEAD").strip().decode() == base
    assert not guardian.approvals


def test_divergent_requires_fresh_confirmation(divergent):
    with pytest.raises(PermissionError, match="confirmation"):
        merge_divergent(divergent, confirm=lambda scope: False)
    assert not (divergent[0] / "workspaces/combined").exists()


def test_divergent_rejects_stale_head(divergent):
    with pytest.raises(PermissionError, match="identity changed"):
        merge_divergent(divergent, heads=(divergent[4][0], "c"*40),
                        confirm=lambda scope: pytest.fail("stale ref"))
    assert not (divergent[0] / "workspaces/combined").exists()


def test_divergent_rejects_tampered_resolution(divergent):
    path = divergent[0] / "source-imports/resolved/resolution.json"
    path.write_text(json.dumps({"main.py": "different\n"}))
    with pytest.raises(PermissionError, match="Resolution evidence"):
        merge_divergent(divergent, confirm=lambda scope: pytest.fail("tampered resolution"))
    assert not (divergent[0] / "workspaces/combined").exists()


def test_divergent_rejects_wrong_parent_tree(divergent):
    with pytest.raises(ValueError, match="parent tree differs"):
        merge_divergent(divergent, review_names=("theirs-review", "ours-review"),
                        review_branches=("review-theirs", "review-ours"),
                        heads=tuple(reversed(divergent[4])))
    assert not (divergent[0] / "workspaces/combined").exists()
    assert not list(divergent[0].parents[3].glob(".developer-divergent-*"))


def test_divergent_revoked_after_git_preparation(divergent, monkeypatch):
    from nexus import developer_workspace as ws
    root, owner, *_ = divergent
    real = ws.build_workspace
    def revoke(*args, **kwargs):
        result = real(*args, **kwargs)
        owner.set_stopped(True)
        return result
    monkeypatch.setattr(ws, "build_workspace", revoke)
    with pytest.raises(PermissionError):
        merge_divergent(divergent)
    assert not (root / "workspaces/combined").exists()
    assert not list(root.parents[3].glob(".developer-divergent-*"))


def test_divergent_merge_survives_managed_backup(divergent):
    from test_developer_workspace import git
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root, _, _, _, heads, _, _ = divergent
    result = merge_divergent(divergent)
    state, manager = root.parents[1], root.parents[3]
    candidate = Candidate(state.name, "b"*40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    target = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    restored = target / "nexus/foundation/workspaces/combined"
    assert git(restored, "rev-list", "--parents", "-n", "1", "HEAD").decode().split() == [
        result["commit_sha"], *heads]
    assert git(restored, "show", "HEAD:main.py") == b"combined\n"
    assert (restored / ".git/nexus-merge.json").is_file()
    assert inventory(target) == (files, dirs)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_resolution_requires_specific_approval_policy(drafts, monkeypatch, replacement, phase):
    root, _, guardian, _ = drafts
    expected = preview(drafts)["identity"]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(conflicts.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == conflicts.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda *a: pytest.fail("Resolution confirmation without approval policy")) if phase == "entry" else (lambda *a: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        resolve(drafts, {"main.py": "combined\n"}, identity=expected, confirm=confirm)
    assert not (root / "source-imports/resolved").exists()


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_divergent_merge_specific_policy_required(divergent, monkeypatch, replacement, phase):
    root, _, guardian, *_ = divergent
    from nexus import developer_workspace as ws
    from test_developer_workspace import git
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(ws.DIVERGENT_ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(name, **kwargs):
            require(name, **kwargs)
            if name == ws.DIVERGENT_ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        merge_divergent(divergent, confirm=confirm)
    assert not (root / "workspaces/combined").exists()
    assert git(root / "workspaces/origin", "rev-parse", "HEAD").strip().decode() == divergent[3]
