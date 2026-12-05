from dataclasses import replace
from pathlib import Path
from threading import RLock

import pytest
from fastapi.testclient import TestClient
from nexus.guardian import Policy
from nexus.main import app
from nexus.operational_monitor import OperationalMonitor, Sample, MIB
from nexus.operational_reproduction import SIGNALS, replay, replay_active


@pytest.mark.parametrize("signal", sorted(SIGNALS))
def test_fixed_synthetic_scenario(signal):
    result = replay(signal)
    assert result["state"] == "passed"
    assert result["signal_detected"] and result["negative_control_passed"]
    assert not result["live_failure_reproduced"]
    assert not result["root_cause_confirmed"] and not result["correction_validated"]


def test_unknown_scenario_rejected():
    with pytest.raises(ValueError):
        replay("arbitrary")
    assert replay_active(["arbitrary"]) == []


def test_cancel_and_time_budget():
    with pytest.raises(PermissionError):
        replay("disk_low", cancelled=lambda: True)
    times = iter([0, 2])
    with pytest.raises(TimeoutError):
        replay("disk_low", clock=lambda: next(times))


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.stopped = False
        self.policy = Policy(allowed=frozenset({"resources.read", "linux.diagnostics.read"}))

    def status(self):
        return {"stopped": self.stopped}


def test_monitor_replays_once_and_invalidates_after_recovery(monkeypatch):
    from nexus import operational_monitor
    calls = []
    def record(signals, **kwargs):
        calls.append(signals)
        return replay_active(signals, **kwargs)
    monkeypatch.setattr(operational_monitor, "replay_active", record)
    clock = [0]
    disk = [100*MIB]
    sample = Sample(0, 1, 10, 100*MIB, 10, 8*1024*MIB, 8*1024*MIB,
                    0, 20*1024*MIB, 4*1024*MIB, None, "ok")
    guardian = Guardian()
    monitor = OperationalMonitor(Path("unused"), guardian, lambda: [],
        collector=lambda *args: replace(sample, at=clock[0], disk_free=disk[0]),
        clock=lambda: clock[0])
    for i in range(5):
        clock[0] = i*60
        monitor.tick()
    assert calls == [["disk_low"]]
    assert monitor.reproduction_report()["items"][0]["state"] == "passed"
    disk[0] = 20*1024*MIB
    clock[0] += 60
    monitor.tick()
    assert monitor.reproduction_report()["items"] == []
    disk[0] = 100*MIB
    for i in range(3):
        clock[0] += 60
        monitor.tick()
    assert len(calls) == 2
    guardian.epoch += 1
    assert monitor.reproduction_report()["items"] == []


def test_endpoint_auth_private_and_stop(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "private")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        url = "/api/v1/resources/operational-reproduction"
        assert client.get(url).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(url).json()["state"] == "disabled"
        app.state.core.guardian.set_stopped(True)
        assert client.get(url).status_code == 403
