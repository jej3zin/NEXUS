"""Source controller: fixed local operations, exact receipts and Git handoff."""
import json
import os
from pathlib import Path
import sys
import tarfile

import pytest

from nexus import developer_source_controller as cli
from nexus import developer_import, developer_patch, developer_conflicts, developer_workspace
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_import import archive
from test_developer_workspace import git

SHA = "a"*64
HEAD = "b"*40
NAMES = ["base", "ours", "theirs"]
RECEIPTS = [SHA, "c"*64, "d"*64]


def private_file(directory, name, raw):
    path = directory / name
    path.write_bytes(raw)
    path.chmod(0o600)
    return str(path), digest(raw)


@pytest.fixture
def inputs(tmp_path):
    directory = tmp_path / "inputs"
    directory.mkdir(mode=0o700)
    return directory


@pytest.mark.parametrize("operation", tuple(cli.ACTIONS))
def test_fixed_operation_and_scope(inputs, monkeypatch, capsys, operation):
    archive_path, archive_sha = private_file(inputs, "source.tar", b"fixture")
    patch_path, patch_sha = private_file(inputs, "change.patch", b"patch")
    choices_path, choices_sha = private_file(inputs, "choices.json", b'{"main.py":"resolved\\n"}')
    sources = ["--sources", *NAMES, "--receipts", *RECEIPTS]
    cases = {
        "import-source": (developer_import, "stage_import",
            ["base", archive_path, archive_sha], ("base", Path(archive_path), archive_sha)),
        "patch-source": (developer_patch, "stage_patch",
            ["base", "ours", SHA, patch_path, patch_sha], ("base", "ours", b"patch", SHA, patch_sha)),
        "preview-conflicts": (cli, "conflict_preview", sources, (NAMES, RECEIPTS)),
        "resolve-conflicts": (developer_conflicts, "resolve_conflicts",
            ["resolved", SHA, choices_path, choices_sha, *sources],
            (NAMES, RECEIPTS, "resolved", SHA, {"main.py": "resolved\n"})),
        "create-workspace": (developer_workspace, "promote_draft",
            ["base", "origin", SHA], ("base", "origin", SHA)),
        "prepare-review": (developer_workspace, "prepare_review",
            ["origin", "ours", "candidate", "review-ours", HEAD, SHA],
            ("origin", "ours", "candidate", "review-ours", HEAD, SHA)),
        "merge-review": (developer_workspace, "merge_review",
            ["candidate", "ours", "merged", "review-ours", HEAD, "e"*40, SHA],
            ("candidate", "ours", "merged", "review-ours", HEAD, "e"*40, SHA)),
        "merge-divergent": (developer_workspace, "merge_divergent",
            ["resolved", SHA, "merged", "--reviews", "candidate", "other",
             "--branches", "review-ours", "review-theirs", "--base", HEAD,
             "--heads", "e"*40, "f"*40, *sources],
            (["candidate", "other"], ["review-ours", "review-theirs"], HEAD,
             ["e"*40, "f"*40], NAMES, RECEIPTS, "resolved", SHA, "merged")),
    }
    module, method, argv, positional = cases[operation]
    root, guardian = object(), object()
    calls = []
    def opening(actions):
        assert actions == {cli.ACTIONS[operation]}
        calls.append("open")
        return root, guardian
    monkeypatch.setattr(cli, "open_managed_controller", opening)
    result = {"state": "prepared", "executable": False}
    def run(*args, **kwargs):
        assert args == (root, guardian, *positional)
        assert kwargs == {"confirm": cli.confirm}
        calls.append("run")
        return result
    monkeypatch.setattr(module, method, run)
    assert cli.main([operation, *argv]) == 0
    assert calls == ["open", "run"]
    output = json.loads(capsys.readouterr().out)
    if operation in {"import-source", "patch-source", "resolve-conflicts"}:
        assert output["receipt_sha256"] == digest((json.dumps(result, sort_keys=True) + "\n").encode())
    else:
        assert output == result


@pytest.mark.parametrize("argv", [
    ["push"], ["clone"], ["shell"], ["system-install"],
    ["create-workspace", "base", "../target", SHA],
    ["create-workspace", "base", "target", "bad"],
    ["prepare-review", "origin", "ours", "target", "main", HEAD, SHA],
    ["merge-review", "candidate", "ours", "target", "review-ours", "bad", HEAD, SHA],
    ["preview-conflicts", "--sources", "base", "ours", "--receipts", *RECEIPTS],
    ["import-source", "base", "/tmp/source.tar", SHA, "--force"],
])
def test_invalid_arguments_never_open_state(monkeypatch, argv):
    monkeypatch.setattr(cli, "open_managed_controller",
                        lambda *a: pytest.fail("invalid source command opened state"))
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2


@pytest.mark.parametrize("case", ["digest", "duplicate", "relative"])
def test_invalid_resolution_input_never_dispatches(inputs, monkeypatch, capsys, case):
    raw = b'{"main.py":"ours\\n","main.py":"theirs\\n"}' if case == "duplicate" else b'{"main.py":"ok\\n"}'
    path, sha = private_file(inputs, "choices.json", raw)
    if case == "digest":
        sha = SHA
    elif case == "relative":
        path = "choices.json"
    monkeypatch.setattr(cli, "open_managed_controller", lambda *a: (None, None))
    monkeypatch.setattr(developer_conflicts, "resolve_conflicts",
                        lambda *a, **kw: pytest.fail("invalid input"))
    assert cli.main(["resolve-conflicts", "resolved", SHA, path, sha,
                     "--sources", *NAMES, "--receipts", *RECEIPTS]) == 1
    assert json.loads(capsys.readouterr().err)["state"] == "operation-unconfirmed"


def test_conflict_preview_denies_before_reading_sources(profile, monkeypatch):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}), approval_required=frozenset({cli.PREVIEW_ACTION})))
    monkeypatch.setattr(developer_conflicts, "preview_conflicts",
                        lambda *a: pytest.fail("preview without approval"))
    with pytest.raises(PermissionError, match="confirmation"):
        cli.conflict_preview(root, guardian, NAMES, RECEIPTS, confirm=lambda s: False)
    assert not guardian.approvals


def test_conflict_preview_revocation_during_confirmation(profile, monkeypatch):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}), approval_required=frozenset({cli.PREVIEW_ACTION})))
    monkeypatch.setattr(developer_conflicts, "preview_conflicts",
                        lambda *a: pytest.fail("revoked preview"))
    def revoke(scope):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        cli.conflict_preview(root, guardian, NAMES, RECEIPTS, confirm=revoke)


@pytest.mark.parametrize("uid,tty", [(0, True), (1000, False)])
def test_confirmation_requires_normal_user_tty(monkeypatch, uid, tty):
    monkeypatch.setattr(os, "getuid", lambda: uid)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: tty)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: tty)
    with pytest.raises(PermissionError):
        cli.confirm("scope")


def test_confirmation_requires_exact_yes(monkeypatch):
    monkeypatch.setattr(os, "getuid", lambda: 1000)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert cli.confirm("scope") is False
    monkeypatch.setattr("builtins.input", lambda prompt: "YES")
    assert cli.confirm("scope") is True


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native source/Git CLI gate")
def test_native_source_to_merge_cli(profile, inputs, monkeypatch, capsys):
    root, _, owner, _ = profile
    guardians, scopes = [], []
    def opening(actions):
        guardian = open_guardian(owner.path.parent, Policy(
            allowed=frozenset({"developer.execute"}), approval_required=frozenset(actions)))
        guardians.append(guardian)
        return root, guardian
    monkeypatch.setattr(cli, "open_managed_controller", opening)
    monkeypatch.setattr(cli, "confirm", lambda s: scopes.append(s) or True)
    def call(*argv):
        assert cli.main(list(argv)) == 0
        return json.loads(capsys.readouterr().out)
    def receipt(name, result):
        expected = digest((root / "source-imports" / name / "receipt.json").read_bytes())
        assert result["receipt_sha256"] == expected
        return expected
    path = inputs / "base.tar"
    sha = archive(path, [("main.py", tarfile.REGTYPE, b"base\n")])
    path.chmod(0o600)
    base_receipt = receipt("base", call("import-source", "base", str(path), sha))
    base = call("create-workspace", "base", "origin", base_receipt)["commit_sha"]
    receipts, heads = [base_receipt], []
    for name in ("ours", "theirs"):
        patch = f"diff --git a/main.py b/main.py\n--- a/main.py\n+++ b/main.py\n@@ -1 +1 @@\n-base\n+{name}\n".encode()
        path, sha = private_file(inputs, name + ".patch", patch)
        child_receipt = receipt(name, call("patch-source", "base", name, base_receipt, path, sha))
        receipts.append(child_receipt)
        review = call("prepare-review", "origin", name, name + "-review", "review-" + name,
                      base, child_receipt)
        heads.append(review["commit_sha"])
    fast = call("merge-review", "ours-review", "ours", "fast", "review-ours", base, heads[0], receipts[1])
    assert fast["commit_sha"] == heads[0]
    sources = ["--sources", *NAMES, "--receipts", *receipts]
    preview = call("preview-conflicts", *sources)
    assert preview["conflicts"] == [{"path": "main.py", "base": "base\n",
                                     "ours": "ours\n", "theirs": "theirs\n"}]
    path, sha = private_file(inputs, "resolution.json", b'{"main.py":"combined\\n"}')
    resolved_sha = receipt("resolved", call("resolve-conflicts", "resolved", preview["identity"],
                                            path, sha, *sources))
    result = call("merge-divergent", "resolved", resolved_sha, "combined",
                  "--reviews", "ours-review", "theirs-review", "--branches", "review-ours",
                  "review-theirs", "--base", base, "--heads", *heads, *sources)
    target = root / "workspaces/combined"
    assert git(target, "rev-list", "--parents", "-n", "1", "HEAD").decode().split() == [
        result["commit_sha"], *heads]
    assert git(target, "show", "HEAD:main.py") == b"combined\n"
    assert git(root / "workspaces/origin", "rev-parse", "HEAD").strip().decode() == base
    assert git(target, "remote") == b""
    assert len(scopes) == 10 and all(not guardian.approvals for guardian in guardians)
    print("NATIVE DEVELOPER SOURCE GIT CLI: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
def test_conflict_preview_discards_result_after_policy_revocation(profile, monkeypatch, replacement):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}), approval_required=frozenset({cli.PREVIEW_ACTION})))
    def changed(*args):
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(cli.PREVIEW_ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
        return {"conflicts": []}
    monkeypatch.setattr(developer_conflicts, "preview_conflicts", changed)
    with pytest.raises(PermissionError, match="approval policy changed"):
        cli.conflict_preview(root, guardian, NAMES, RECEIPTS, confirm=lambda s: True)
