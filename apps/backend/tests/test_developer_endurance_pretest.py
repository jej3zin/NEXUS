"""The 72h prerequisite is evidence only, never execution authority."""
import pytest

from nexus.developer_endurance import EndurancePlan, validate_completion
from nexus.developer_endurance_ledger import record_intent, record_terminal, record_completion, require_pretest, require_prior_pilot

RUN = "d"*32
PRETEST = EndurancePlan("a"*40, "b"*64, "c"*64, "8h")
SOAK = EndurancePlan("a"*40, "b"*64, "c"*64, "72h")


@pytest.fixture
def managed(tmp_path):
    root = tmp_path/"managed"
    (root/"endurance/ledger").mkdir(parents=True, mode=0o700)
    root.chmod(0o700)
    (root/"endurance").chmod(0o700)
    return root


def complete(root, plan):
    record_intent(root, RUN, plan)
    result = validate_completion(plan, run_id=RUN, observed_scope=plan.scope(),
                                 elapsed_seconds=plan.minimum_seconds,
                                 rounds=plan.minimum_rounds, samples=plan.minimum_rounds,
                                 exact_matches=3*plan.minimum_rounds, pass_event=plan.pass_event,
                                 exit_code=0, continuous=True, cleanup_verified=True,
                                 integrity_verified=True)
    record_completion(root, RUN, result)


def test_matching_pretest_required(managed):
    with pytest.raises(PermissionError):
        require_pretest(managed, SOAK)
    complete(managed, PRETEST)
    require_pretest(managed, SOAK)


@pytest.mark.parametrize("state", [None, "interrupted", "failed", "cancelled"])
def test_incomplete_pretest_never_qualifies(managed, state):
    record_intent(managed, RUN, PRETEST)
    if state is not None:
        record_terminal(managed, RUN, state=state)
    with pytest.raises(PermissionError):
        require_pretest(managed, SOAK)


@pytest.mark.parametrize("plan", [
    EndurancePlan("e"*40, "b"*64, "c"*64, "8h"),
    EndurancePlan("a"*40, "e"*64, "c"*64, "8h"),
    EndurancePlan("a"*40, "b"*64, "e"*64, "8h"),
    EndurancePlan("a"*40, "b"*64, "c"*64, "pilot"),
])
def test_other_candidate_or_mode_does_not_qualify(managed, plan):
    complete(managed, plan)
    with pytest.raises(PermissionError):
        require_pretest(managed, SOAK)


def test_no_extra_prerequisite_for_8h_or_pilot(managed):
    require_pretest(managed, PRETEST)
    require_pretest(managed, EndurancePlan("a"*40, "b"*64, "c"*64, "pilot"))


@pytest.mark.parametrize("target", [PRETEST, SOAK])
def test_long_mode_requires_same_candidate_pilot(managed, target):
    with pytest.raises(PermissionError, match="pilot prerequisite"):
        require_prior_pilot(managed, target)
    complete(managed, EndurancePlan("a"*40, "b"*64, "c"*64, "pilot"))
    require_prior_pilot(managed, target)


@pytest.mark.parametrize("candidate", [
    EndurancePlan("e"*40, "b"*64, "c"*64, "pilot"),
    EndurancePlan("a"*40, "e"*64, "c"*64, "pilot"),
    EndurancePlan("a"*40, "b"*64, "e"*64, "pilot"),
    PRETEST,
])
def test_other_pilot_cannot_authorize_long_mode(managed, candidate):
    complete(managed, candidate)
    with pytest.raises(PermissionError, match="pilot prerequisite"):
        require_prior_pilot(managed, PRETEST)


def test_interrupted_pilot_never_qualifies(managed):
    record_intent(managed, RUN, EndurancePlan("a"*40, "b"*64, "c"*64, "pilot"))
    record_terminal(managed, RUN, state="interrupted")
    with pytest.raises(PermissionError):
        require_prior_pilot(managed, PRETEST)
