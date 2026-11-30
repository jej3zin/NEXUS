from hashlib import sha256
from pathlib import Path
import sys

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.self_development import CHECKS, ReviewLedger
from nexus import selfdev_controller as controller
from nexus.selfdev_archive import ACTION as ARCHIVE
from nexus.selfdev_backup import ACTION as BACKUP
from nexus.selfdev_evidence import REVIEW_ACTION
from nexus.selfdev_inventory import ACTION as INVENTORY
from nexus.selfdev_manual import ACTION as REVIEW
from nexus.selfdev_retention import ACTION as CATALOG


@pytest.fixture
def case(tmp_path, monkeypatch):
    checks = []
    monkeypatch.setattr(controller, "maintenance_account", lambda uid: "maintainer")
    monkeypatch.setattr(controller, "check_maintenance_boundary",
                        lambda **kwargs: checks.append(kwargs))
    guardian = RuntimeGuardian(tmp_path / "guardian.db", Policy(allowed=frozenset({
        controller.READ_ACTION, REVIEW_ACTION, INVENTORY, BACKUP, REVIEW, ARCHIVE, CATALOG, "guardian.stop",
    })))
    ledger = ReviewLedger(tmp_path / "review.db", allowed_paths=frozenset({"example.py"}))
    proposal = ledger.submit(objective="Example", rationale="Manual review", risk="low",
                             base_sha="a" * 40, candidate_sha="b" * 40,
                             paths=["example.py"], provenance="Synthetic test")
    service = controller.MaintenanceController(guardian, ledger, maintenance_uid=1200,
                                              agent_uid=1300, storage=tmp_path)
    return service, guardian, ledger, proposal, checks


def test_composes_read_inventory_evidence_and_backup(case):
    service, _, _, proposal, checks = case
    assert service.read_proposal(proposal["id"]) == proposal
    assert service.inventory({"example.py": b"pass"})["parsed"] == 1
    artifacts = {key: key.encode() for key in CHECKS}
    manifest = {"proposal_digest": proposal["digest"], "candidate_sha": "b" * 40,
                "checks": {key: {"passed": True, "sha256": sha256(data).hexdigest()}
                           for key, data in artifacts.items()}}
    assert service.inspect_evidence(proposal["id"], manifest, artifacts)["all_digests_match"]
    backup = service.snapshot()
    assert service.inspect_snapshot(backup["data"], backup["sha256"])["counts"] == {
        "selfdev_proposals": 1, "selfdev_events": 1}
    assert len(checks) > 5
    assert service.read_proposal(proposal["id"])["state"] == "pending"


def test_inventory_scope_is_controller_scope(case):
    with pytest.raises(PermissionError):
        case[0].inventory({"other.py": b"pass"})


def test_stop_blocks_composed_operations(case):
    service, guardian, _, proposal, _ = case
    guardian.set_stopped(True)
    for operation in (lambda: service.read_proposal(proposal["id"]),
                      lambda: service.inventory({"example.py": b"pass"}), service.snapshot):
        with pytest.raises(PermissionError):
            operation()


def test_boundary_rechecked(case, monkeypatch):
    def denied(**kwargs):
        raise PermissionError("Boundary revoked")
    monkeypatch.setattr(controller, "check_maintenance_boundary", denied)
    with pytest.raises(PermissionError, match="Boundary revoked"):
        case[0].read_proposal(case[3]["id"])


def test_wrong_database_path_denied(case):
    service, guardian, ledger, _, _ = case
    with pytest.raises(PermissionError, match="paths"):
        controller.MaintenanceController(guardian, ledger, maintenance_uid=1200,
                                         agent_uid=1300, storage=Path("/other"))


def test_no_implicit_policy_expansion(case):
    service, guardian, _, _, _ = case
    with pytest.raises(PermissionError):
        service.require("system.execute")
    assert "system.execute" not in guardian.policy.allowed


def test_manual_review_through_controller(case, monkeypatch):
    service, _, ledger, proposal, _ = case
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    answers = iter(["rejected", "Not accepted", f"rejected {'b' * 40} {proposal['digest']}"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert service.review(proposal["id"], reviewer="maintainer")["state"] == "rejected"
    assert ledger.get(proposal["id"])["state"] == "rejected"


def test_archive_roundtrip(case, tmp_path):
    service, _, ledger, proposal, _ = case
    (tmp_path / "backups").mkdir(mode=0o700)
    archive = service.archive_snapshot()
    assert archive["live_database_changed"] is False
    result = service.inspect_archive(archive["archive_id"])
    assert result["counts"] == {"selfdev_proposals": 1, "selfdev_events": 1}
    assert result["live_database_changed"] is False
    assert ledger.get(proposal["id"]) == proposal


def test_archive_missing_directory(case):
    with pytest.raises(FileNotFoundError):
        case[0].archive_snapshot()


def test_archive_directory_symlink(case, tmp_path):
    target = tmp_path / "other"
    target.mkdir(mode=0o700)
    (tmp_path / "backups").symlink_to(target, target_is_directory=True)
    with pytest.raises(OSError):
        case[0].archive_snapshot()
    assert not list(target.iterdir())


def test_archive_tampering(case, tmp_path):
    (tmp_path / "backups").mkdir(mode=0o700)
    archive_id = case[0].archive_snapshot()["archive_id"]
    (tmp_path / "backups" / (archive_id + ".sqlite")).write_bytes(b"modified")
    with pytest.raises(ValueError, match="digest"):
        case[0].inspect_archive(archive_id)


def test_archive_stop(case, tmp_path):
    service, guardian, _, _, _ = case
    (tmp_path / "backups").mkdir(mode=0o700)
    archive_id = service.archive_snapshot()["archive_id"]
    guardian.set_stopped(True)
    with pytest.raises(PermissionError):
        service.archive_snapshot()
    with pytest.raises(PermissionError):
        service.inspect_archive(archive_id)


def test_archive_requires_explicit_policy(case, tmp_path):
    _, _, ledger, _, _ = case
    guardian = RuntimeGuardian(tmp_path / "guardian.db", Policy(allowed=frozenset({BACKUP})))
    service = controller.MaintenanceController(guardian, ledger, maintenance_uid=1200,
                                              agent_uid=1300, storage=tmp_path)
    (tmp_path / "backups").mkdir(mode=0o700)
    with pytest.raises(PermissionError):
        service.archive_snapshot()
    assert not list((tmp_path / "backups").iterdir())


def test_retention_report_through_controller(case, tmp_path):
    service, guardian, _, _, _ = case
    (tmp_path / "backups").mkdir(mode=0o700)
    archive = service.archive_snapshot()
    result = service.backup_retention_report()
    assert result["archives"][0]["archive_id"] == archive["archive_id"]
    assert result["archives"][0]["recommendation"] == "keep"
    assert result["deletion_authorized"] is False
    guardian.set_stopped(True)
    with pytest.raises(PermissionError):
        service.backup_retention_report()


def test_prepare_recovery_copy(case, tmp_path):
    service, _, ledger, proposal, _ = case
    (tmp_path / "backups").mkdir(mode=0o700)
    (tmp_path / "recovery").mkdir(mode=0o700)
    archive_id = service.archive_snapshot()["archive_id"]
    result = service.prepare_recovery_copy(archive_id)
    assert result["history_consistent"] and result["recovery_copy_prepared"]
    assert result["live_database_changed"] is False
    assert (tmp_path / "recovery" / (archive_id + ".sqlite")).read_bytes() == (
        tmp_path / "backups" / (archive_id + ".sqlite")).read_bytes()
    assert ledger.get(proposal["id"]) == proposal
    with pytest.raises(FileExistsError):
        service.prepare_recovery_copy(archive_id)


def test_recovery_rejects_tampered_archive(case, tmp_path):
    service, _, _, _, _ = case
    (tmp_path / "backups").mkdir(mode=0o700)
    (tmp_path / "recovery").mkdir(mode=0o700)
    archive_id = service.archive_snapshot()["archive_id"]
    (tmp_path / "backups" / (archive_id + ".sqlite")).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="digest"):
        service.prepare_recovery_copy(archive_id)
    assert not list((tmp_path / "recovery").iterdir())


def test_recovery_stopped(case, tmp_path):
    service, guardian, _, _, _ = case
    (tmp_path / "backups").mkdir(mode=0o700)
    (tmp_path / "recovery").mkdir(mode=0o700)
    archive_id = service.archive_snapshot()["archive_id"]
    guardian.set_stopped(True)
    with pytest.raises(PermissionError):
        service.prepare_recovery_copy(archive_id)
    assert not list((tmp_path / "recovery").iterdir())


def test_review_rejects_claimed_identity(case):
    service, _, ledger, proposal, _ = case
    with pytest.raises(PermissionError, match="Reviewer does not match"):
        service.review(proposal["id"], reviewer="someone-else")
    assert ledger.get(proposal["id"])["state"] == "pending"


def test_review_rechecks_session_before_recording(case, monkeypatch):
    service, _, ledger, proposal, _ = case
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    answers = iter(["rejected", "Manual", f"rejected {'b' * 40} {proposal['digest']}"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    calls = iter([True, True, False])
    def account(uid):
        if not next(calls):
            raise PermissionError("Session revoked")
        return "maintainer"
    monkeypatch.setattr(controller, "maintenance_account", account)
    with pytest.raises(PermissionError, match="Session revoked"):
        service.review(proposal["id"], reviewer="maintainer")
    assert ledger.get(proposal["id"])["state"] == "pending"
