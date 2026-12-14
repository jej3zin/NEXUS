import pytest
from fastapi.testclient import TestClient

from nexus.main import app
from nexus.robotics_simulation import GridPlan, trace_plan


@pytest.mark.parametrize(("plan", "reason", "completed"), [
    ({"moves": ["west"]}, "boundary", 0),
    ({"moves": ["east", "east"], "obstacles": [[2, 0]]}, "obstacle", 1),
    ({"moves": ["east", "north", "wait"]}, None, 3),
    ({"moves": ["north", "north"], "fault": {"kind": "interlock_open", "before_step": 2}}, "interlock_open", 1),
    ({"moves": ["wait"], "fault": {"kind": "emergency_stop", "before_step": 1}}, "emergency_stop", 0),
    ({"moves": ["east"], "fault": {"kind": "telemetry_lost", "before_step": 1}}, "telemetry_lost", 0),
])
def test_virtual_trace(plan, reason, completed):
    result = trace_plan(GridPlan.model_validate(plan))
    assert result["mode"] == "simulation"
    assert result["reason"] == reason
    assert result["completed"] == completed
    assert len(result["trace"]) == completed + 1
    assert result["stopped_before"] == (completed + 1 if reason else None)


def test_simulation_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    url = "/api/v1/robotics/grid-simulation"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.post(url, json={"moves": ["east"]}).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        for plan in ({"moves": ["east"] * 65}, {"moves": ["south"], "obstacles": [[0, 0]]},
                     {"moves": ["wait"], "fault": {"kind": "telemetry_lost", "before_step": 2}},
                     {"moves": ["wait"], "obstacles": [[True, 1]]}):
            assert client.post(url, json=plan).status_code == 422
        assert client.post(url, json={"moves": ["east", "wait"]}).json()["trace"] == [[0, 0], [1, 0], [1, 0]]
        app.state.core.guardian.set_stopped(True)
        assert client.post(url, json={"moves": ["east"]}).status_code == 403


def test_physical_commands_rejected():
    for field, value in [
        ("device", "/dev/ttyUSB0"),
        ("execute", True),
        ("hardware", True),
    ]:
        with pytest.raises(ValueError):
            GridPlan.model_validate({
                "moves": ["east"],
                field: value
            })
