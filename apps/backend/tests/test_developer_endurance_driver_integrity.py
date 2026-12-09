"""Driver input admission using real release digests and private storage.

Only the independent supervisor identity is simulated. No services start.
"""
import os

import pytest

from nexus import developer_endurance_driver as driver
from nexus.developer_endurance import EndurancePlan
from nexus.developer_endurance_systemd import ServiceSpec
from nexus.startup_integrity import tree_digest

RUN = "d" * 32
SHA = "a" * 40


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    if os.getuid() == 0:
        pytest.skip("Driver requires a normal user")
    managed = tmp_path / "managed"
    release = managed / "releases" / SHA
    models = managed / "endurance/models"
    runs = managed / "endurance/runs"
    approvals = managed / "approvals"
    for directory in (managed, release.parent, release, approvals,
                      models.parent, models, runs):
        directory.mkdir(mode=0o700)
    driver._private_file(release / "approved-release", (SHA + "\n").encode())
    driver._private_file(release / "fixture.py", b"fixture release\n")
    driver._private_file(models / "fixture-model", b"fixture model bytes")
    plan = EndurancePlan(SHA, tree_digest(release), tree_digest(models), "pilot")
    approval = approvals / (SHA + ".sha256")
    driver._private_file(approval, (plan.release_digest + "\n").encode())
    spec = ServiceSpec(plan, RUN, "nexus-endurance-supervisor-" + RUN + ".service",
                       str(runs / RUN))
    observed = []
    monkeypatch.setattr(driver, "_supervisor", lambda value: observed.append(value))
    worker = driver.SystemdDriver(managed, spec, check_exclusive=lambda: None)
    return worker, plan, release, models, approval, observed


def test_exact_inputs_are_verified(candidate):
    worker, plan, _, _, _, observed = candidate
    assert worker.verify(plan, RUN, lambda: None) is True
    assert worker.verified and not worker.attempted
    assert observed == [worker.spec]


@pytest.mark.parametrize("change", ["approval", "identity", "release", "model", "symlink"])
def test_changed_candidate_is_not_verified(candidate, change):
    worker, plan, release, models, approval, _ = candidate
    if change == "approval":
        approval.write_text("f" * 64 + "\n")
    elif change == "identity":
        (release / "approved-release").write_text("f" * 40 + "\n")
    elif change == "release":
        (release / "fixture.py").write_bytes(b"changed release")
    elif change == "model":
        (models / "fixture-model").write_bytes(b"changed model")
    else:
        (models / "fixture-model").unlink()
        (models / "fixture-model").symlink_to(release / "fixture.py")
    with pytest.raises((PermissionError, ValueError)):
        worker.verify(plan, RUN, lambda: None)
    assert not worker.verified and not worker.attempted


def test_revocation_during_verification_prevents_admission(candidate):
    worker, plan, _, _, _, _ = candidate

    def revoke():
        raise PermissionError("Revoked")

    with pytest.raises(PermissionError, match="Revoked"):
        worker.verify(plan, RUN, revoke)
    assert not worker.verified and not worker.attempted


@pytest.mark.parametrize("failure", ["mutation", "revocation"])
def test_failed_reverification_invalidates_previous_success(candidate, failure):
    worker, plan, release, _, _, _ = candidate
    assert worker.verify(plan, RUN, lambda: None) is True

    def check():
        if failure == "revocation":
            raise PermissionError("Revoked")

    if failure == "mutation":
        (release / "fixture.py").write_bytes(b"changed after verification")
    with pytest.raises(PermissionError):
        worker.verify(plan, RUN, check)
    assert not worker.verified and not worker.attempted
    with pytest.raises(PermissionError, match="start not permitted"):
        worker.start(plan, RUN, lambda: None)
