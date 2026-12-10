"""Managed admission for bounded G6 recovery; no native service execution."""
import pytest

from nexus.developer_endurance import EndurancePlan
from nexus.developer_endurance_ledger import record_intent, read_run
from nexus.inference_reservation import endurance_reservation, MARKER
from nexus import developer_endurance_recovery as recovery
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile

RUN = "d"*32
PLAN = EndurancePlan("a"*40, "b"*64, "c"*64, "pilot")


@pytest.fixture
def abandoned(profile):
    root, managed, owner, worker = profile
    ledger = managed/"endurance/ledger"
    ledger.mkdir(parents=True, mode=0o700)
    ledger.parent.chmod(0o700)
    record_intent(managed, RUN, PLAN)
    with endurance_reservation(managed, RUN):
        pass
    return root, managed, owner, worker


def test_authorized_recovery_attempt(abandoned, monkeypatch):
    root, managed, _, worker = abandoned
    monkeypatch.setattr(recovery, "verify_quiescent", lambda run, **kw: run == RUN)
    result = recovery.reconcile_pending(root, worker, cancelled=lambda: False)
    assert result == {"state": "reconciled", "run_id": RUN,
                      "terminal_state": "interrupted", "authorization_to_execute": False}
    assert not (managed/MARKER).exists()
    assert read_run(managed, RUN)["terminal"]["state"] == "interrupted"


def test_read_permission_alone_cannot_reconcile(abandoned, monkeypatch):
    root, managed, owner, _ = abandoned
    reader = open_guardian(owner.path.parent, Policy(allowed=frozenset({"developer.read"})))
    monkeypatch.setattr(recovery, "verify_quiescent",
                        lambda *a, **kw: pytest.fail("Unauthorized recovery observation"))
    with pytest.raises(PermissionError):
        recovery.reconcile_pending(root, reader, cancelled=lambda: False)
    assert (managed/MARKER).exists()
    assert read_run(managed, RUN)["terminal"] is None


@pytest.mark.parametrize("reason", ["cancelled", "expired"])
def test_recovery_admission_deadline(abandoned, monkeypatch, reason):
    root, managed, _, worker = abandoned
    if reason == "expired":
        monkeypatch.setattr(recovery, "RECOVERY_BUDGET_SECONDS", 0)
    monkeypatch.setattr(recovery, "verify_quiescent",
                        lambda *a, **kw: pytest.fail("Expired or cancelled attempt"))
    with pytest.raises((PermissionError, TimeoutError)):
        recovery.reconcile_pending(root, worker, cancelled=lambda: reason == "cancelled")
    assert (managed/MARKER).exists()
    assert read_run(managed, RUN)["terminal"] is None


def test_uncertain_native_cleanup_retains_marker(abandoned, monkeypatch):
    root, managed, _, worker = abandoned
    monkeypatch.setattr(recovery, "verify_quiescent", lambda *a, **kw: False)
    with pytest.raises(PermissionError):
        recovery.reconcile_pending(root, worker, cancelled=lambda: False)
    assert (managed/MARKER).exists()
    assert read_run(managed, RUN)["terminal"] is None


@pytest.mark.parametrize("resume", [False, True])
def test_stop_before_publication_preserves_reservation(abandoned, monkeypatch, resume):
    root, managed, owner, worker = abandoned
    monkeypatch.setattr(recovery, "verify_quiescent", lambda *a, **kw: True)
    original = worker.authorized_publication

    def stopped_publication(epoch, actions):
        owner.set_stopped(True)
        if resume:
            owner.set_stopped(False)
        return original(epoch, actions)

    monkeypatch.setattr(worker, "authorized_publication", stopped_publication)
    with pytest.raises(PermissionError):
        recovery.reconcile_pending(root, worker, cancelled=lambda: False)
    assert (managed/MARKER).exists()
    assert read_run(managed, RUN)["terminal"] is None
