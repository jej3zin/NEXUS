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
