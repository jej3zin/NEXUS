"""Controller checks use disposable roots; no real systemd actions."""
import importlib.util
from pathlib import Path
import sys

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
spec = importlib.util.spec_from_file_location("managed_install", HERE / "managed-install.py")
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)

from nexus.guardian import Policy
from nexus.guardian_storage import provision_guardian
from nexus.schema import initialize_schema
from nexus.local_update_policy import Candidate
from nexus.local_update_guardian import scope

C = Candidate("a" * 40, "b" * 40)


def test_controller_adopts_provisioned_shared_guardian(tmp_path):
    legacy, security = tmp_path / "legacy", tmp_path / "security"
    legacy.mkdir(mode=0o700)
    security.mkdir(mode=0o700)
    db = legacy / "nexus.db"
    initialize_schema(db)
    owner = provision_guardian(security, db, Policy(
        allowed=frozenset({"guardian.stop", "guardian.resume"})),
        confirmed_quiesced=True)
    guardian = controller.controller_guardian(security)
    assert guardian.shared_control
    with pytest.raises(PermissionError):
        guardian.approve(controller.ACTION, scope(C))
    owner.set_stopped(False)
    token = guardian.approve(controller.ACTION, scope(C))
    owner.set_stopped(True)
    owner.set_stopped(False)
    with pytest.raises(PermissionError):
        guardian.require(controller.ACTION, scope=scope(C), approval=token)


def test_controller_refuses_unprovisioned_security(tmp_path):
    security = tmp_path / "security"
    security.mkdir(mode=0o700)
    with pytest.raises(FileNotFoundError):
        controller.controller_guardian(security)
    assert not list(security.iterdir())


def test_stale_candidate_denied_before_evidence_or_service_calls(tmp_path, monkeypatch):
    root = tmp_path / "managed"
    (root / "releases" / C.head_sha).mkdir(parents=True)
    (root / "current").symlink_to("releases/" + C.head_sha)
    monkeypatch.setattr(controller, "approved_release", lambda *_: pytest.fail("stale release checked"))
    with pytest.raises(PermissionError, match="Stale installation base"):
        controller.evidence_for(root, C, tmp_path / "missing.json")


def test_review_required_before_reading_report(tmp_path):
    with pytest.raises(PermissionError, match="Explicit code"):
        controller.verify_staged(tmp_path, C, tmp_path / "missing.json",
            report_sha256="", executor_sha256="", seed_sha256="", artifact_sha256="",
            reviewed=False)
