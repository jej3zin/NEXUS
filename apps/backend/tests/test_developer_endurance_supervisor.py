"""G6 protocol tests with real shared Guardian and synthetic driver.

These tests do not execute Ollama, systemd or the endurance workload.
"""
import pytest

from nexus.developer_endurance import ACTION, EndurancePlan
from nexus import developer_endurance_supervisor as supervisor
from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_storage import open_guardian
from test_developer_access import profile


class Driver:
    def __init__(self):
        self.started = False
        self.stopped = False
        self.run_id = None
        self.state = "succeeded"
        self.clean = True
        self.verified = True
        self.start_error = False

    def verify(self, plan, run_id, check):
        check()
        return self.verified

    def start(self, plan, run_id, check):
        check()
        self.plan, self.run_id = plan, run_id
        self.started = True
        if self.start_error:
            raise RuntimeError("Partial start")

    def poll(self, run_id):
        assert run_id == self.run_id
        return self.state

    def stop(self, run_id):
        assert run_id == self.run_id
        self.stopped = True

    def quiescent(self, run_id):
        return self.stopped and self.clean

    def completion(self, run_id):
        assert self.stopped
        return dict(observed_scope=self.plan.scope(), elapsed_seconds=0.5,
                    rounds=3, samples=4, exact_matches=9,
                    pass_event=self.plan.pass_event, exit_code=0)


@pytest.fixture
def setup(profile, monkeypatch):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({ACTION, "system.execute"})))
    plan = EndurancePlan("a"*40, "b"*64, "c"*64, "pilot")
    t = 0

    def clock():
        nonlocal t
        t += 1
        return t, t

    monkeypatch.setattr(supervisor, "_clock", clock)
    monkeypatch.setattr(supervisor, "POLL_SECONDS", 0)
    return root, owner, guardian, plan, Driver()


def grant(guardian, plan):
    return guardian.approve(ACTION, plan.scope(), consumer=supervisor.CONSUMER)


def run(setup, token, cancelled=lambda: False):
    root, _, guardian, plan, driver = setup
    return supervisor.supervise(root, guardian, plan, token, driver, cancelled=cancelled)


def test_shared_one_use_approval_and_cleanup(setup):
    _, _, guardian, plan, driver = setup
    token = grant(guardian, plan)
    result = run(setup, token)
    assert result["state"] == "observations_validated"
    assert result["integration_allowed"] is False
    assert driver.stopped
    with pytest.raises(PermissionError):
        run(setup, token)


def test_wrong_consumer_and_scope_never_start(setup):
    _, _, guardian, plan, driver = setup
    for token in (guardian.approve(ACTION, plan.scope()),
                  guardian.approve(ACTION, "other", consumer=supervisor.CONSUMER)):
        with pytest.raises(PermissionError):
            run(setup, token)
        assert not driver.started
    with pytest.raises(PermissionError):
        guardian.approve("system.execute", plan.scope(), consumer=supervisor.CONSUMER)


def test_legacy_guardian_cannot_issue_g6_consumer(tmp_path):
    db = tmp_path / "guardian.db"
    db.touch()
    guardian = RuntimeGuardian(db, Policy(approval_required=frozenset({ACTION})))
    with pytest.raises(PermissionError):
        guardian.approve(ACTION, "test", consumer=supervisor.CONSUMER)


@pytest.mark.parametrize("failure", ["cancel", "stop_resume", "unknown", "failed",
                                     "partial_start", "cleanup", "integrity"])
def test_fail_closed(setup, failure):
    _, owner, guardian, plan, driver = setup
    cancel = lambda: False
    if failure == "cancel":
        cancel = lambda: driver.started
    elif failure == "stop_resume":
        def revoke():
            owner.set_stopped(True)
            owner.set_stopped(False)
            return "succeeded"
        driver.poll = lambda _: revoke()
    elif failure in {"unknown", "failed"}:
        driver.state = failure
    elif failure == "partial_start":
        driver.start_error = True
    elif failure == "cleanup":
        driver.clean = False
    elif failure == "integrity":
        driver.verified = False
    with pytest.raises((PermissionError, RuntimeError)):
        run(setup, grant(guardian, plan), cancel)
    if failure == "integrity":
        assert not driver.started
    else:
        assert driver.stopped


@pytest.mark.parametrize("next_clock", [(31, 31), (1, 4), (-1, -1)])
def test_continuity_refuses_gap_suspend_and_regression(monkeypatch, next_clock):
    times = iter([(0, 0), next_clock])
    monkeypatch.setattr(supervisor, "_clock", lambda: next(times))
    c = supervisor.Continuity()
    with pytest.raises(RuntimeError, match="continuity"):
        c.observe()


def test_timeout_stops_run(setup, monkeypatch):
    _, _, guardian, plan, driver = setup
    driver.state = "running"
    t = 0
    def clock():
        nonlocal t
        t += 29
        return t, t
    monkeypatch.setattr(supervisor, "_clock", clock)
    with pytest.raises(TimeoutError):
        run(setup, grant(guardian, plan))
    assert driver.stopped


def test_long_mode_cannot_pass_with_short_supervisor_observation(setup):
    root, owner, guardian, _, driver = setup
    plan = EndurancePlan("a"*40, "b"*64, "c"*64, "8h")
    with pytest.raises(ValueError, match="duration too short"):
        run((root, owner, guardian, plan, driver), grant(guardian, plan))
    assert driver.stopped
