import subprocess

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.local_update_guardian import ACTION, scope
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
    guardian = RuntimeGuardian(tmp_path / "db", policy)
    other = RuntimeGuardian(tmp_path / "db", policy)
    candidate = Candidate("a" * 40, "b" * 40)
    calls = []
    observed_units = []

    def run(argv, **kwargs):
        calls.append(argv)
        if argv[0] == "systemd-run" and revoke:
            other.set_stopped(True)
            other.set_stopped(False)
        return subprocess.CompletedProcess(argv, 0, stdout=status, stderr="")

    monkeypatch.setattr(supervisor.subprocess, "run", run)
    token = guardian.approve(ACTION, scope(candidate))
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
    assert stop == ["systemctl", "--user", "stop", unit]
    if revoke:
        assert len(calls) == 2
