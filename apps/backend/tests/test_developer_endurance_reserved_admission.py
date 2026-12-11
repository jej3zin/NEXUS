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
    monkeypatch.setattr(driver, "hold_sleep",
                        lambda *a: pytest.fail("Rejected admission requested host inhibitor"))
    monkeypatch.setattr(driver, "SystemdDriver",
                        lambda *a, **kw: pytest.fail("Rejected admission constructed driver"))
    return root, managed, guardian


@pytest.mark.parametrize("reason", ["missing", "wrong_scope", "cancelled", "missing_pretest", "missing_pilot"])
def test_rejected_admission_never_reserves_inference(admission, reason):
    root, managed, guardian = admission
    plan = EndurancePlan("a"*40, "b"*64, "c"*64,
                         {"missing_pretest": "72h", "missing_pilot": "8h"}.get(reason, "pilot"))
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


def _spec(managed, release="a"*40):
    plan = EndurancePlan(release, "b"*64, "c"*64, "pilot")
    return ServiceSpec(plan, RUN, "nexus-endurance-supervisor-"+RUN+".service",
                       str(managed/"endurance/runs"/RUN))


def test_other_release_rejected_even_with_matching_approval(admission):
    root, managed, guardian = admission
    spec = _spec(managed, "f"*40)
    token = guardian.approve(ACTION, spec.plan.scope(), consumer=CONSUMER)
    with pytest.raises(PermissionError, match="selected G6 release"):
        run_reserved(root, guardian, spec, token, cancelled=lambda: False)
    assert not list((managed/"endurance/ledger").iterdir())
    assert not (managed/MARKER).exists()


@pytest.mark.parametrize("response", [False, None, 1, "YES"])
def test_confirm_reserved_requires_literal_human_confirmation(admission, monkeypatch, response):
    root, managed, guardian = admission
    monkeypatch.setattr(driver, "run_reserved", lambda *a, **kw: pytest.fail("Unconfirmed run dispatched"))
    monkeypatch.setattr(guardian, "approve", lambda *a, **kw: pytest.fail("Unconfirmed grant issued"))
    with pytest.raises(PermissionError, match="confirmation declined"):
        driver.confirm_reserved(root, guardian, _spec(managed),
                                confirm=lambda review: response, cancelled=lambda: False)
    assert not (managed/MARKER).exists()


def test_confirm_reserved_same_instance_exact_single_use_approval(admission, monkeypatch):
    root, managed, guardian = admission
    spec = _spec(managed)
    observations = []

    def confirm(review):
        assert review["release_sha"] == spec.plan.release_sha
        assert review["release_digest"] == spec.plan.release_digest
        assert review["model_store_digest"] == spec.plan.model_store_digest
        assert review["scope"] == spec.plan.scope()
        assert review["mode"] == "pilot"
        assert review["integration_allowed"] is False
        observations.append("confirmed")
        return True

    def consume(selected, instance, reviewed, approval, *, cancelled):
        assert selected == root and instance is guardian and reviewed is spec
        assert observations == ["confirmed"]
        instance.require(ACTION, scope=spec.plan.scope(), approval=approval, consumer=CONSUMER)
        with pytest.raises(PermissionError):
            instance.require(ACTION, scope=spec.plan.scope(), approval=approval, consumer=CONSUMER)
        observations.append("consumed")
        return {"synthetic": True}

    monkeypatch.setattr(driver, "run_reserved", consume)
    assert driver.confirm_reserved(root, guardian, spec, confirm=confirm,
                                   cancelled=lambda: False) == {"synthetic": True}
    assert observations == ["confirmed", "consumed"]
    assert not (managed/MARKER).exists()


def test_confirm_reserved_revocation_during_review(admission, profile, monkeypatch):
    root, managed, guardian = admission
    owner = profile[2]
    monkeypatch.setattr(guardian, "approve", lambda *a, **kw: pytest.fail("Revoked grant issued"))
    monkeypatch.setattr(driver, "run_reserved", lambda *a, **kw: pytest.fail("Revoked run dispatched"))

    def confirm(review):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True

    with pytest.raises(PermissionError):
        driver.confirm_reserved(root, guardian, _spec(managed), confirm=confirm,
                                cancelled=lambda: False)
    assert not (managed/MARKER).exists()


def test_long_mode_refused_before_confirmation_without_prior_pilot(admission):
    root, managed, guardian = admission
    plan = EndurancePlan("a"*40, "b"*64, "c"*64, "8h")
    spec = ServiceSpec(plan, RUN, "nexus-endurance-supervisor-"+RUN+".service",
                       str(managed/"endurance/runs"/RUN))
    with pytest.raises(PermissionError, match="pilot prerequisite"):
        driver.confirm_reserved(root, guardian, spec,
                                confirm=lambda _: pytest.fail("Ineligible review displayed"),
                                cancelled=lambda: False)
    assert not (managed/MARKER).exists()
    assert not list((managed/"endurance/ledger").iterdir())


@pytest.mark.parametrize("failure", ["unavailable", "cancelled"])
def test_inhibitor_failure_before_intent_releases_inference(admission, monkeypatch, failure):
    from contextlib import contextmanager
    from nexus.inference_reservation import InferenceBusy

    root, managed, guardian = admission
    spec = _spec(managed)
    events = []
    cancelled = False

    @contextmanager
    def inhibit(run_id):
        nonlocal cancelled
        assert run_id == RUN
        assert not (managed/MARKER).exists()
        assert not list((managed/"endurance/ledger").iterdir())
        with pytest.raises(InferenceBusy):
            with normal_inference(managed):
                pytest.fail("Exclusive lease not held")
        events.append("acquire")
        try:
            if failure == "unavailable":
                raise PermissionError("Inhibitor unavailable")
            cancelled = True
            yield lambda: None
        finally:
            events.append("release")

    monkeypatch.setattr(driver, "hold_sleep", inhibit)
    token = guardian.approve(ACTION, spec.plan.scope(), consumer=CONSUMER)
    with pytest.raises(PermissionError, match="Inhibitor unavailable|G6 cancelled"):
        run_reserved(root, guardian, spec, token, cancelled=lambda: cancelled)
    assert events == ["acquire", "release"]
    assert not (managed/MARKER).exists()
    assert not list((managed/"endurance/ledger").iterdir())
    with normal_inference(managed):
        pass
