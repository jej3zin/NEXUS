import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.local_update_guardian import ACTION, CONSUMER, scope, require_validation, require_running
from nexus.local_update_policy import Candidate


@pytest.fixture
def guardian(tmp_path):
    return RuntimeGuardian(tmp_path / "guardian.db", Policy(
        allowed=frozenset({"guardian.stop", "guardian.resume"}),
        approval_required=frozenset({ACTION}),
    ))


def test_single_use_candidate_grant(guardian):
    candidate = Candidate("a" * 40, "b" * 40)
    token = guardian.approve(ACTION, scope(candidate), consumer=CONSUMER)
    require_validation(guardian, candidate, token)
    with pytest.raises(PermissionError):
        require_validation(guardian, candidate, token)


def test_wrong_candidate_denied(guardian):
    candidate = Candidate("a" * 40, "b" * 40)
    token = guardian.approve(ACTION, scope(candidate), consumer=CONSUMER)
    with pytest.raises(PermissionError):
        require_validation(guardian, Candidate("a" * 40, "c" * 40), token)


def test_stop_revokes_grant(guardian):
    candidate = Candidate("a" * 40, "b" * 40)
    token = guardian.approve(ACTION, scope(candidate), consumer=CONSUMER)
    guardian.set_stopped(True)
    with pytest.raises(PermissionError):
        require_running(guardian)
    guardian.set_stopped(False)
    with pytest.raises(PermissionError):
        require_validation(guardian, candidate, token)


def test_missing_approval_denied(guardian):
    with pytest.raises(PermissionError):
        require_validation(guardian, Candidate("a" * 40, "b" * 40), "")


@pytest.mark.parametrize("approval", ["arbitrary", "issued"])
def test_validation_never_bypasses_single_use_grant(guardian, approval):
    candidate = Candidate("a"*40, "b"*40)
    token = guardian.approve(ACTION, scope(candidate), consumer=CONSUMER) if approval == "issued" else "arbitrary"
    guardian.policy = Policy(allowed=frozenset({ACTION}))
    with pytest.raises(PermissionError):
        require_validation(guardian, candidate, token)
