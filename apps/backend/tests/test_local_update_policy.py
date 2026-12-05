import pytest

from nexus.local_update_policy import (
    Candidate, Evidence, REQUIRED_CHECKS, UpdateMode, integration_eligible,
)


BASE = "a" * 40
HEAD = "b" * 40
CANDIDATE = Candidate(BASE, HEAD)


def eligible(**overrides):
    args = dict(candidate=CANDIDATE, evidence=Evidence(CANDIDATE, REQUIRED_CHECKS),
                current_base=BASE, guardian_allowed=True, approved=CANDIDATE)
    args.update(overrides)
    return integration_eligible(**args)


def test_supervised_candidate_eligible():
    assert eligible()


@pytest.mark.parametrize("check", sorted(REQUIRED_CHECKS))
def test_every_check_required(check):
    assert not eligible(evidence=Evidence(CANDIDATE, REQUIRED_CHECKS - {check}))


@pytest.mark.parametrize("overrides", [
    {"guardian_allowed": False},
    {"approved": None},
    {"approved": Candidate(BASE, "c" * 40)},
    {"current_base": "c" * 40},
    {"evidence": Evidence(Candidate(BASE, "c" * 40), REQUIRED_CHECKS)},
    {"mode": UpdateMode.DISABLED},
    {"mode": UpdateMode.AUTONOMOUS},
])
def test_fail_closed(overrides):
    assert not eligible(**overrides)


@pytest.mark.parametrize("sha", ["master", "abc", "../repo", "A" * 40])
def test_invalid_sha(sha):
    with pytest.raises(ValueError):
        Candidate(BASE, sha)


def test_noop_rejected():
    with pytest.raises(ValueError):
        Candidate(BASE, BASE)
