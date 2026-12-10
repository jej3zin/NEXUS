import pytest

from nexus.developer_endurance import EndurancePlan
from nexus.developer_endurance_systemd import ServiceSpec, parse_status

RUN = "d"*32
INV = "e"*32


def spec(mode="pilot", **changes):
    return ServiceSpec(**({"plan": EndurancePlan("a"*40, "b"*64, "c"*64, mode),
                          "run_id": RUN,
                          "supervisor": "nexus-endurance-supervisor-"+RUN+".service",
                          "run_directory": "/private/g6/"+RUN} | changes))


def status(s, **changes):
    fields = {"Id": s.unit, "LoadState": "loaded", "ActiveState": "active",
              "SubState": "running", "Result": "success", "ExecMainCode": "0",
              "ExecMainStatus": "0", "InvocationID": INV,
              "ControlGroup": "/user.slice/test.slice/"+s.unit}
    return "\n".join(f"{k}={v}" for k,v in (fields | changes).items())


@pytest.mark.parametrize("mode, budget", [("pilot", 900), ("8h", 36000), ("72h", 324000)])
def test_service_properties_fixed(mode, budget):
    s = spec(mode)
    p = s.properties()
    assert "RuntimeMaxSec="+str(budget) in p
    assert "BindsTo="+s.supervisor in p
    assert "After="+s.supervisor in p
    assert "KillMode=control-group" in p
    assert "Restart=no" in p
    assert s.stop_command()[-1] == s.unit


@pytest.mark.parametrize("change", [
    {"run_id": "../unsafe"}, {"supervisor": "nexus-managed-backend.service"},
    {"supervisor": "nexus-endurance-supervisor-"+"f"*32+".service"},
    {"run_directory": "/private/%n/"+RUN}, {"run_directory": "/private/../"+RUN},
    {"run_directory": "/private/other"}, {"run_directory": "/private with space/"+RUN},
])
def test_reject_unbound_or_unsafe_inputs(change):
    with pytest.raises(ValueError):
        spec(**change)


def test_observation_binds_invocation():
    s = spec()
    assert parse_status(s, status(s))["state"] == "running"
    raw = status(s, SubState="exited", ExecMainCode="1")
    assert parse_status(s, raw, expected_invocation=INV)["state"] == "succeeded"
    with pytest.raises(PermissionError):
        parse_status(s, raw, expected_invocation="f"*32)


@pytest.mark.parametrize("change", [
    {"SubState": "exited", "ExecMainCode": "2"},
    {"SubState": "exited", "ExecMainStatus": "1"},
    {"SubState": "exited", "Result": "oom-kill"},
    {"ActiveState": "failed", "SubState": "failed"},
])
def test_failed_service_cannot_pass(change):
    s = spec()
    assert parse_status(s, status(s, **change))["state"] == "failed"


@pytest.mark.parametrize("change", [
    {"InvocationID": "0"*32}, {"Id": "other.service"}, {"LoadState": "not-found"},
    {"ControlGroup": "/other.service"}, {"ControlGroup": ""}, {"SubState": "unknown"},
])
def test_missing_identity_or_state_fails_closed(change):
    s = spec()
    with pytest.raises((ValueError, RuntimeError)):
        parse_status(s, status(s, **change))


def test_duplicate_fields_rejected():
    s = spec()
    with pytest.raises(ValueError):
        parse_status(s, status(s)+"\nExecMainStatus=0")


@pytest.mark.parametrize("active, sub, code, status_code, result, expected", [
    ("active", "exited", "1", "0", "success", "succeeded"),
    ("failed", "failed", "1", "1", "exit-code", "failed"),
    ("inactive", "dead", "1", "0", "success", "failed"),
])
def test_terminal_empty_cgroup_requires_previous_same_invocation(active, sub, code, status_code, result, expected):
    s = spec()
    group = "/user.slice/test.slice/" + s.unit
    raw = status(s, ActiveState=active, SubState=sub, ExecMainCode=code,
                 ExecMainStatus=status_code, Result=result, ControlGroup="")
    with pytest.raises(RuntimeError):
        parse_status(s, raw)
    with pytest.raises(RuntimeError):
        parse_status(s, raw, expected_invocation=INV)
    with pytest.raises(RuntimeError):
        parse_status(s, raw, expected_cgroup=group)
    with pytest.raises(PermissionError):
        parse_status(s, raw, expected_invocation="f"*32, expected_cgroup=group)
    with pytest.raises(RuntimeError):
        parse_status(s, raw, expected_invocation=INV, expected_cgroup="/other.service")
    assert parse_status(s, raw, expected_invocation=INV, expected_cgroup=group) == {
        "state": expected, "invocation": INV, "cgroup": group}


def test_running_empty_or_changed_cgroup_rejected():
    s = spec()
    group = "/user.slice/test.slice/" + s.unit
    with pytest.raises(RuntimeError):
        parse_status(s, status(s, ControlGroup=""), expected_invocation=INV,
                     expected_cgroup=group)
    with pytest.raises(PermissionError):
        parse_status(s, status(s, ControlGroup="/other.slice/"+s.unit),
                     expected_invocation=INV, expected_cgroup=group)
