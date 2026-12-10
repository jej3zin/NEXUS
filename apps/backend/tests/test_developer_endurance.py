import dataclasses

import pytest

from nexus.developer_endurance import EndurancePlan, MODES, validate_completion


def plan(mode="pilot", **changes):
    return EndurancePlan(**({"release_sha": "a"*40, "release_digest": "b"*64,
                            "model_store_digest": "c"*64, "mode": mode} | changes))


def observations(p):
    return dict(run_id="d"*32, observed_scope=p.scope(),
                elapsed_seconds=max(192.648, p.minimum_seconds),
                rounds=p.minimum_rounds, samples=p.minimum_rounds*2,
                exact_matches=p.minimum_rounds*3, pass_event=p.pass_event,
                exit_code=0, continuous=True, cleanup_verified=True,
                integrity_verified=True)


@pytest.mark.parametrize("mode, seconds, rounds, args", [
    ("pilot", 0, 3, ()),
    ("8h", 28800, 120, ("--pretest-8h",)),
    ("72h", 259200, 1080, ("--soak-72h",)),
])
def test_fixed_modes(mode, seconds, rounds, args):
    p = plan(mode)
    assert (p.minimum_seconds, p.minimum_rounds, p.pilot_arguments()) == (seconds, rounds, args)
    assert p.timeout_seconds > seconds
    result = validate_completion(p, **observations(p))
    assert result["state"] == "observations_validated"
    assert result["integration_allowed"] is False


def test_scope_binds_release_inventory_and_mode():
    p = plan()
    assert p.scope() == plan().scope()
    for change in ({"release_sha": "e"*40}, {"release_digest": "e"*64},
                   {"model_store_digest": "e"*64}, {"mode": "8h"},
                   {"mode": "72h"}):
        assert plan(**change).scope() != p.scope()
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.mode = "72h"
    with pytest.raises(TypeError):
        MODES["arbitrary"] = (0, 1, 999999, "PASS")


@pytest.mark.parametrize("change", [
    {"release_sha": "a"*39}, {"release_sha": "A"*40},
    {"release_digest": ""}, {"model_store_digest": None},
    {"mode": "--soak-72h"}, {"mode": "shell"}, {"mode": True},
])
def test_invalid_admission(change):
    with pytest.raises(ValueError):
        plan(**change)


@pytest.mark.parametrize("change", [
    {"run_id": "../run"}, {"exit_code": 1}, {"exit_code": False},
    {"continuous": False}, {"continuous": 1}, {"cleanup_verified": False},
    {"integrity_verified": False}, {"pass_event": "ENDURANCE_PILOT_PASS"},
    {"elapsed_seconds": 28799.999}, {"elapsed_seconds": 36001},
    {"elapsed_seconds": float("nan")}, {"elapsed_seconds": float("inf")},
    {"elapsed_seconds": True}, {"rounds": 119}, {"rounds": 120.0},
    {"samples": 119}, {"exact_matches": 359}, {"exact_matches": 361},
])
def test_long_run_refuses_incomplete_evidence(change):
    p = plan("8h")
    with pytest.raises(ValueError):
        validate_completion(p, **(observations(p) | change))


def test_scope_mismatch_cannot_be_reused():
    p = plan("72h")
    with pytest.raises(PermissionError):
        validate_completion(p, **(observations(p) | {"observed_scope": plan("8h").scope()}))


def test_pilot_cannot_claim_longer_mode_or_extra_rounds():
    p = plan()
    with pytest.raises(ValueError):
        validate_completion(p, **(observations(p) | {"rounds": 4, "exact_matches": 12}))
    with pytest.raises(ValueError):
        validate_completion(plan("72h"), **(observations(plan("72h")) |
                                            {"elapsed_seconds": 28800, "rounds": 120}))
