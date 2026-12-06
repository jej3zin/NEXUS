"""Exact patches preserve the reviewed draft and never execute project code."""
import json
import tarfile

import pytest

from nexus import developer_patch as patch
from nexus.developer_import import IMPORT_ACTION, stage_import
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_import import archive

DIFF = b"diff --git a/main.py b/main.py\n--- a/main.py\n+++ b/main.py\n@@ -1,2 +1,2 @@\n-old\n+new\n keep\n"


@pytest.fixture
def draft(profile, tmp_path):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({IMPORT_ACTION, patch.ACTION})))
    source = tmp_path / "source.tar"
    sha = archive(source, [("main.py", tarfile.REGTYPE, b"old\nkeep\n"),
                           ("other.txt", tarfile.REGTYPE, b"untouched\n"),
                           ("empty", tarfile.DIRTYPE, b"")])
    stage_import(root, guardian, "original", source, sha, confirm=lambda scope: True)
    original = root / "source-imports/original"
    receipt_sha = patch.digest((original / "receipt.json").read_bytes())
    return root, owner, guardian, original, receipt_sha


def invoke(draft, data=DIFF, *, target="edited", confirm=lambda scope: True):
    root, _, guardian, _, receipt_sha = draft
    return patch.stage_patch(root, guardian, "original", target, data,
                             receipt_sha, patch.digest(data), confirm=confirm)


def test_patch_creates_independent_draft(draft):
    root, _, guardian, original, receipt_sha = draft
    scopes = []
    result = invoke(draft, confirm=lambda scope: scopes.append(scope) or True)
    target = root / "source-imports/edited"
    assert scopes[0].startswith(f"source-patch:original:edited:{receipt_sha}:{patch.digest(DIFF)}:")
    assert result == json.loads((target / "receipt.json").read_text())
    assert result["parent_receipt_sha256"] == receipt_sha
    assert result["executable"] is False and result["changed"] == ["main.py"]
    assert (target / "change.patch").read_bytes() == DIFF
    assert (target / "source/main.py").read_bytes() == b"new\nkeep\n"
    assert (target / "source/other.txt").read_bytes() == b"untouched\n"
    assert (target / "source/empty").is_dir()
    assert (original / "source/main.py").read_bytes() == b"old\nkeep\n"
    assert not (target / "source/.git").exists()
    assert not guardian.approvals
    with pytest.raises(FileExistsError):
        invoke(draft)


@pytest.mark.parametrize("data", [
    DIFF.replace(b"-old", b"-wrong"),
    DIFF.replace(b"-1,2", b"-2,2"),
    DIFF.replace(b"+1,2", b"+1,3"),
    DIFF.replace(b"+1,2", b"+2,2"),
    DIFF.replace(b"main.py", b"../outside"),
    DIFF.replace(b"main.py", b".git/config"),
    DIFF.replace(b"main.py", b"missing.py"),
    DIFF.replace(b"b/main.py", b"b/other.txt"),
    DIFF.replace(b"--- a/main.py", b"new file mode 100644\n--- /dev/null"),
    DIFF + DIFF,
    DIFF.replace(b"+new", b"+old"),
    DIFF[:-1],
])
def test_invalid_patch_denied_before_confirmation(draft, data):
    root, _, _, _, _ = draft
    with pytest.raises(ValueError):
        invoke(draft, data, confirm=lambda scope: pytest.fail("invalid patch confirmed"))
    assert not (root / "source-imports/edited").exists()


def test_source_tamper_rejected(draft):
    root, _, _, original, _ = draft
    (original / "source/main.py").write_bytes(b"tampered\n")
    with pytest.raises(PermissionError, match="reviewed receipt"):
        invoke(draft)
    assert not (root / "source-imports/edited").exists()


def test_source_extra_file_rejected(draft):
    root, _, _, original, _ = draft
    (original / "source/extra.py").touch(mode=0o600)
    with pytest.raises(PermissionError, match="reviewed receipt"):
        invoke(draft)
    assert not (root / "source-imports/edited").exists()


def test_source_change_during_confirmation_rejected(draft):
    root, _, _, original, _ = draft
    def change(scope):
        (original / "source/main.py").write_bytes(b"modified\n")
        return True
    with pytest.raises(PermissionError):
        invoke(draft, confirm=change)
    assert not (root / "source-imports/edited").exists()
    assert not list(root.parents[3].glob(".developer-patch-*"))


def test_confirmation_and_revocation(draft):
    root, owner, _, _, _ = draft
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(draft, confirm=lambda scope: False)
    def revoke(scope):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        invoke(draft, confirm=revoke)
    assert not (root / "source-imports/edited").exists()


def test_patch_draft_recovered_with_original(draft):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root, _, _, original, _ = draft
    invoke(draft)
    state = root.parents[1]
    manager = root.parents[3]
    candidate = Candidate(state.name, "b" * 40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    target = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    imports = target / "nexus/foundation/source-imports"
    assert inventory(target) == (files, dirs)
    assert (imports / "original/source/main.py").read_bytes() == b"old\nkeep\n"
    assert (imports / "edited/source/main.py").read_bytes() == b"new\nkeep\n"
    assert (imports / "edited/change.patch").read_bytes() == DIFF
