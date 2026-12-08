"""Export is a separate, bounded operation, not a transaction authorization."""
import json
import os
import stat

import pytest

from nexus import developer_evidence_export as export
from nexus import developer_apps_controller as cli
from nexus import developer_app_plan as planner
from nexus import developer_app_recovery as recovery
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_app_plan import local_db

RESULT = {"kind": "diagnostic", "authorization_to_execute": False, "value": "teste"}


@pytest.fixture
def worker(profile):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({export.ACTION})))
    return root, owner, guardian


def invoke(worker, name="report", result=None, confirm=lambda scope: True):
    return export.export_evidence(worker[0], worker[2], name,
                                  RESULT if result is None else result, confirm=confirm)


def directory(worker):
    return worker[0].parents[3] / "developer-app-exports"


def test_export_exact_json_private_and_independent(worker):
    scopes = []
    result = invoke(worker, confirm=lambda scope: scopes.append(scope) or True)
    target = directory(worker) / "report.json"
    raw = target.read_bytes()
    assert raw == recovery.encoded(RESULT)
    assert result["path"] == str(target) and result["sha256"] == digest(raw)
    assert result["bytes"] == len(raw)
    assert scopes == [f"apps-evidence-export:report:{digest(raw)}"]
    assert result["authorization_to_execute"] is False
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert stat.S_IMODE(target.parent.stat().st_mode) == 0o700
    assert target.stat().st_nlink == 1
    assert not target.is_relative_to(worker[0].parents[1])
    assert not worker[2].approvals
    assert not list(worker[0].parents[3].glob(".developer-export-*"))


@pytest.mark.parametrize("name", ["../bad", "/tmp/bad", "a/b"])
def test_invalid_export_name_never_confirms(worker, name):
    with pytest.raises(ValueError):
        invoke(worker, name, confirm=lambda s: pytest.fail("invalid name"))
    assert not directory(worker).exists()


@pytest.mark.parametrize("result", [[], {"authorization_to_execute": True},
                                      {"authorization_to_execute": 1}])
def test_invalid_result_never_confirms(worker, result):
    with pytest.raises(PermissionError):
        invoke(worker, result=result, confirm=lambda s: pytest.fail("invalid result"))
    assert not directory(worker).exists()


def test_export_refusal_preserves_no_file(worker):
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(worker, confirm=lambda s: False)
    assert not directory(worker).exists()


def test_revocation_during_confirmation(worker):
    def revoke(scope):
        worker[1].set_stopped(True)
        worker[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        invoke(worker, confirm=revoke)
    assert not directory(worker).exists()


def test_export_does_not_overwrite(worker):
    invoke(worker)
    original = (directory(worker) / "report.json").read_bytes()
    with pytest.raises(FileExistsError):
        invoke(worker, result={"different": "value"}, confirm=lambda s: pytest.fail("collision"))
    assert (directory(worker) / "report.json").read_bytes() == original


def test_export_rejects_symlink_registry(worker, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o700)
    directory(worker).symlink_to(outside, target_is_directory=True)
    with pytest.raises((ValueError, PermissionError)):
        invoke(worker, confirm=lambda s: pytest.fail("unsafe directory"))
    assert not list(outside.iterdir())


def test_export_capacity(worker, monkeypatch):
    monkeypatch.setattr(export, "MAX_EXPORTS", 1)
    invoke(worker)
    with pytest.raises(ValueError, match="capacity exceeded"):
        invoke(worker, "second")
    assert not (directory(worker) / "second.json").exists()


def test_export_size_limit(worker, monkeypatch):
    monkeypatch.setattr(export, "MAX_EXPORT", 4)
    with pytest.raises(ValueError, match="capacity"):
        invoke(worker, confirm=lambda s: pytest.fail("oversized result"))
    assert not directory(worker).exists()


def test_export_no_replace_even_on_publication_race(worker, monkeypatch):
    real = os.link
    def collision(source, target, **kwargs):
        target.write_bytes(b"other owner result")
        target.chmod(0o600)
        return real(source, target, **kwargs)
    monkeypatch.setattr(export.os, "link", collision)
    with pytest.raises(FileExistsError):
        invoke(worker)
    assert (directory(worker) / "report.json").read_bytes() == b"other owner result"
    assert not list(worker[0].parents[3].glob(".developer-export-*"))


def test_cli_export_requires_separate_scope_and_policy(worker, monkeypatch, capsys):
    root, owner, _ = worker
    scopes = []
    def opening(actions):
        assert actions == {planner.ACTION, export.ACTION}
        return root, open_guardian(owner.path.parent, Policy(
            allowed=frozenset({"developer.execute"}), approval_required=frozenset(actions)))
    monkeypatch.setattr(cli, "open_managed_controller", opening)
    monkeypatch.setattr(cli, "dispatch", lambda *a, **kw: RESULT)
    monkeypatch.setattr(cli, "confirm", lambda s: scopes.append(s) or True)
    assert cli.main(["preview-remove", "fixture", "--export", "report"]) == 0
    out = capsys.readouterr()
    assert json.loads(out.out) == RESULT
    assert json.loads(out.err)["state"] == "exported"
    assert scopes == [f"apps-evidence-export:report:{digest(recovery.encoded(RESULT))}"]


def test_cli_export_failure_reports_completed_operation(worker, monkeypatch, capsys):
    monkeypatch.setattr(cli, "open_managed_controller", lambda *a: (worker[0], worker[2]))
    monkeypatch.setattr(cli, "dispatch", lambda *a, **kw: RESULT)
    monkeypatch.setattr(cli, "confirm", lambda s: False)
    assert cli.main(["storage", "--export", "report"]) == 1
    out = capsys.readouterr()
    assert json.loads(out.out) == RESULT
    assert json.loads(out.err)["state"] == "operation-completed-export-unconfirmed"
    assert not directory(worker).exists()


def test_cli_collision_refused_before_dispatch(worker, monkeypatch, capsys):
    invoke(worker)
    monkeypatch.setattr(cli, "open_managed_controller", lambda *a: (worker[0], worker[2]))
    monkeypatch.setattr(cli, "dispatch", lambda *a, **kw: pytest.fail("collision"))
    assert cli.main(["storage", "--export", "report"]) == 1
    assert json.loads(capsys.readouterr().err)["state"] == "refused"


@pytest.mark.parametrize("operation", cli.BLOCKED)
def test_blocked_commands_cannot_export(monkeypatch, operation):
    monkeypatch.setattr(cli, "open_managed_controller", lambda *a: pytest.fail("blocked command"))
    with pytest.raises(SystemExit) as exc:
        cli.main([operation, "--export", "report"])
    assert exc.value.code == 2


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native Pacman plan export handoff")
def test_native_exported_plan_recovery_handoff(worker, tmp_path, monkeypatch, capsys):
    root, owner, _ = worker
    database = local_db(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "open_managed_controller", lambda actions: (root, open_guardian(
        owner.path.parent, Policy(allowed=frozenset({"developer.execute"}),
                                  approval_required=frozenset(actions)))))
    monkeypatch.setattr(cli, "confirm", lambda scope: True)
    before = {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    assert cli.main(["preview-remove", "fixture", "--export", "plan"]) == 0
    out = capsys.readouterr()
    plan = json.loads(out.out)
    receipt = json.loads(out.err)
    raw = cli.local_input(receipt["path"], export.MAX_EXPORT, receipt["sha256"])
    assert recovery.validate_plan(json.loads(raw), plan["plan_sha256"])["name"] == "fixture"
    assert before == {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    assert not (database / "db.lck").exists()
    print("NATIVE DEVELOPER EVIDENCE EXPORT HANDOFF: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_operation_specific_policy_required(worker, monkeypatch, replacement, phase):
    guardian = worker[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(export.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == export.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(worker, confirm=confirm)
    assert not (directory(worker) / "report.json").exists()
