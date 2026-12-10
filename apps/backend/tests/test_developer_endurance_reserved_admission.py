"""Admission failures must never leave a G6 intent or inference marker.

The managed Guardian and filesystem are real fixtures; native supervisor
identity is simulated and no systemd service is launched by these tests.
"""
import pytest

from nexus.developer_endurance import ACTION, EndurancePlan
from nexus.developer_endurance_driver import run_reserved
from nexus.developer_endurance_systemd import ServiceSpec
from nexus.developer_endurance_supervisor import CONSUMER
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from nexus.inference_reservation import LOCK, MARKER, normal_inference
from nexus import developer_endurance_driver as driver
from test_developer_access import profile

RUN = "d"*32


@pytest.fixture
def admission(profile, monkeypatch):
    root, managed, owner, _ = profile
    ledger = managed/"endurance/ledger"
    ledger.mkdir(parents=True, mode=0o700)
    ledger.parent.chmod(0o700)
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({ACTION})))
    monkeypatch.setattr(driver, "_supervisor", lambda spec: None)
    monkeypatch.setattr(driver, "SystemdDriver",
                        lambda *a, **kw: pytest.fail("Rejected admission constructed driver"))
    return root, managed, guardian


@pytest.mark.parametrize("reason", ["missing", "wrong_scope", "cancelled", "missing_pretest"])
def test_rejected_admission_never_reserves_inference(admission, reason):
    root, managed, guardian = admission
    plan = EndurancePlan("a"*40, "b"*64, "c"*64,
                         "72h" if reason == "missing_pretest" else "pilot")
    spec = ServiceSpec(plan, RUN, "nexus-endurance-supervisor-"+RUN+".service",
                       str(managed/"endurance/runs"/RUN))
    token = None if reason == "missing" else guardian.approve(
        ACTION, "different-scope" if reason == "wrong_scope" else plan.scope(),
        consumer=CONSUMER)
    with pytest.raises(PermissionError):
        run_reserved(root, guardian, spec, token,
                     cancelled=lambda: reason == "cancelled")
    assert not (managed/MARKER).exists()
    assert not (managed/LOCK).exists()
    assert not list((managed/"endurance/ledger").iterdir())
    with normal_inference(managed):
        pass


def test_installation_lock_rejects_supervisor_before_intent(admission):
    import fcntl
    import os
    from nexus.inference_reservation import InferenceBusy

    root, managed, guardian = admission
    plan = EndurancePlan("a"*40, "b"*64, "c"*64, "pilot")
    spec = ServiceSpec(plan, RUN, "nexus-endurance-supervisor-"+RUN+".service",
                       str(managed/"endurance/runs"/RUN))
    token = guardian.approve(ACTION, plan.scope(), consumer=CONSUMER)
    fd = os.open(managed/"install.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(InferenceBusy):
            run_reserved(root, guardian, spec, token, cancelled=lambda: False)
        assert not (managed/MARKER).exists()
        assert not (managed/LOCK).exists()
        assert not list((managed/"endurance/ledger").iterdir())
    finally:
        os.close(fd)


@pytest.mark.parametrize("busy", ["inference", "recovery"])
def test_busy_reservation_does_not_publish_new_intent(admission, busy):
    from contextlib import nullcontext
    from nexus.inference_reservation import InferenceBusy, endurance_reservation, recover_reservation

    root, managed, guardian = admission
    plan = EndurancePlan("a"*40, "b"*64, "c"*64, "pilot")
    spec = ServiceSpec(plan, RUN, "nexus-endurance-supervisor-"+RUN+".service",
                       str(managed/"endurance/runs"/RUN))
    other = "e"*32
    if busy == "recovery":
        with endurance_reservation(managed, other):
            pass
    token = guardian.approve(ACTION, plan.scope(), consumer=CONSUMER)
    with normal_inference(managed) if busy == "inference" else nullcontext():
        with pytest.raises(InferenceBusy):
            run_reserved(root, guardian, spec, token, cancelled=lambda: False)
    assert not list((managed/"endurance/ledger").iterdir())
    if busy == "recovery":
        assert (managed/MARKER).read_text() == other + "\n"
        recover_reservation(managed, other, verify_quiescent=lambda key: key == other)
    else:
        assert not (managed/MARKER).exists()
