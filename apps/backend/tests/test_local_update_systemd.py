import subprocess

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.local_update_guardian import ACTION, CONSUMER, scope
from nexus.local_update_policy import Candidate
from nexus.local_update_supervisor import supervise_unit
import nexus.local_update_supervisor as supervisor


@pytest.mark.parametrize("revoke, status, expected", [
    (False, "ActiveState=active\nSubState=exited\nResult=success\nExecMainStatus=0\n", 0),
    (False, "ActiveState=failed\nResult=exit-code\nExecMainStatus=1\n", 1),
    (True, "", None),
])
def test_managed_unit_lifecycle(tmp_path, monkeypatch, revoke, status, expected):
    policy = Policy(allowed=frozenset({"guardian.stop", "guardian.resume"}),
                    approval_required=frozenset({ACTION}))
    path = tmp_path / "db"
    RuntimeGuardian(path, policy)
    path.chmod(0o600)
    guardian = RuntimeGuardian(path, policy, shared_control=True)
    other = RuntimeGuardian(path, policy, shared_control=True)
    candidate = Candidate("a" * 40, "b" * 40)
    calls = []
    observed_units = []

    def run(argv, **kwargs):
        calls.append(argv)
        if argv[0] == "/usr/bin/systemd-run" and revoke:
            other.set_stopped(True)
            other.set_stopped(False)
        return subprocess.CompletedProcess(argv, 0, stdout=status, stderr="")

    monkeypatch.setattr(supervisor.subprocess, "run", run)
    token = guardian.approve(ACTION, scope(candidate), consumer=CONSUMER)
    if revoke:
        with pytest.raises(PermissionError):
            supervise_unit(guardian, candidate, token, ("/trusted/executor",), on_unit=observed_units.append)
    else:
        assert supervise_unit(guardian, candidate, token, ("/trusted/executor",), on_unit=observed_units.append) == expected
    start, stop = calls[0], calls[-1]
    unit = next(arg.split("=", 1)[1] for arg in start if arg.startswith("--unit="))
    assert observed_units == [unit]
    assert start[-2:] == ["--service-unit", unit]
    assert "--property=KillMode=control-group" in start
    assert stop == ["/usr/bin/systemctl", "--user", "stop", unit]
    if revoke:
        assert len(calls) == 2


def test_local_guardian_cannot_launch(tmp_path, monkeypatch):
    policy = Policy(approval_required=frozenset({ACTION}))
    guardian = RuntimeGuardian(tmp_path/"db", policy)
    candidate = Candidate("a"*40, "b"*40)
    token = guardian.approve(ACTION, scope(candidate), consumer=CONSUMER)
    monkeypatch.setattr(supervisor.subprocess, "run", lambda *a, **kw: pytest.fail("Launched without shared Guardian"))
    with pytest.raises(PermissionError):
        supervise_unit(guardian, candidate, token, ("/trusted/executor",))


def test_wrong_consumer_cannot_launch(tmp_path, monkeypatch):
    policy = Policy(approval_required=frozenset({ACTION}))
    path = tmp_path/"db"
    RuntimeGuardian(path, policy)
    path.chmod(0o600)
    guardian = RuntimeGuardian(path, policy, shared_control=True)
    candidate = Candidate("a"*40, "b"*40)
    token = guardian.approve(ACTION, scope(candidate))
    monkeypatch.setattr(supervisor.subprocess, "run", lambda *a, **kw: pytest.fail("Launched with wrong consumer"))
    with pytest.raises(PermissionError):
        supervise_unit(guardian, candidate, token, ("/trusted/executor",))


@pytest.mark.parametrize("when",["before","during"])
def test_developer_admission_revocation_kills_validation(tmp_path,monkeypatch,when):
    policy=Policy(approval_required=frozenset({ACTION}))
    path=tmp_path/"db"
    RuntimeGuardian(path,policy)
    path.chmod(0o600)
    guardian=RuntimeGuardian(path,policy,shared_control=True)
    candidate=Candidate("a"*40,"b"*40)
    token=guardian.approve(ACTION,scope(candidate),consumer=CONSUMER)
    calls=[]
    def run(argv,**kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv,0,stdout="",stderr="")
    def check():
        if when=="before" or calls:
            raise PermissionError("Developer revoked")
    monkeypatch.setattr(supervisor.subprocess,"run",run)
    with pytest.raises(PermissionError,match="Developer revoked"):
        supervise_unit(guardian,candidate,token,("/trusted/executor",),check_admission=check)
    if when=="before":
        assert not calls
    else:
        assert len(calls)==2
        assert calls[0][0]=="/usr/bin/systemd-run"
        assert calls[1][:3]==["/usr/bin/systemctl","--user","stop"]


@pytest.mark.parametrize("change", ["deny", "allow", "late", "ambiguous"])
def test_supervisor_refuses_invalid_completion(tmp_path, monkeypatch, change):
    policy = Policy(approval_required=frozenset({ACTION}))
    path = tmp_path / "db"
    RuntimeGuardian(path, policy)
    path.chmod(0o600)
    guardian = RuntimeGuardian(path, policy, shared_control=True)
    candidate = Candidate("a"*40, "b"*40)
    token = guardian.approve(ACTION, scope(candidate), consumer=CONSUMER)
    epoch = guardian.epoch
    clock = [100.0]
    monkeypatch.setattr(supervisor.time, "monotonic", lambda: clock[0])
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        status = "ActiveState=active\nSubState=exited\nResult=success\nExecMainStatus=0\n"
        if argv[0] == "/usr/bin/systemctl" and "show" in argv:
            if change in {"deny", "allow"}:
                with guardian.lock:
                    guardian.policy = Policy(allowed=frozenset({ACTION}) if change == "allow" else frozenset())
                assert guardian.epoch == epoch
            elif change == "late":
                clock[0] += 11
            else:
                status += "Result=success\n"
        return subprocess.CompletedProcess(argv, 0, stdout=status, stderr="")

    monkeypatch.setattr(supervisor.subprocess, "run", run)
    error = TimeoutError if change == "late" else RuntimeError if change == "ambiguous" else PermissionError
    with pytest.raises(error):
        supervise_unit(guardian, candidate, token, ("/trusted/executor",), timeout=10)
    assert len(calls) == 3
    assert calls[-1][:3] == ["/usr/bin/systemctl", "--user", "stop"]
    assert calls[0][0] == "/usr/bin/systemd-run"
