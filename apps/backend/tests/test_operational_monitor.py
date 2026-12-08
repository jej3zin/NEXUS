from dataclasses import replace
from pathlib import Path
from threading import RLock
from types import SimpleNamespace

import pytest

from nexus.guardian import Policy
from nexus.operational_monitor import (
    HISTORY, MIB, OperationalMonitor, Sample, Trends, process_metrics,
)


def sample(at=0, **changes):
    return replace(Sample(at, 1, 10, 100*MIB, 10, 8*MIB*1024, 8*MIB*1024,
                          2*MIB*1024, 20*MIB*1024, 4*MIB*1024, 100, "ok"), **changes)


def test_process_metrics_live():
    start, rss, fds = process_metrics()
    assert start >= 0 and rss > 0 and fds > 0


def test_pressure_persistence_and_dedup():
    trends = Trends()
    for i in range(2):
        assert trends.add(sample(i*60, effective_ram_available=100*MIB)) == []
    assert trends.add(sample(120, effective_ram_available=100*MIB)) == ["effective_ram_low"]
    assert trends.add(sample(180, effective_ram_available=100*MIB)) == []
    trends.add(sample(240))
    assert trends.report(240)["signals"] == []


def test_database_corruption_signal_immediate():
    trends = Trends()
    assert trends.add(sample(database="needs_review")) == ["database_needs_review"]


def test_host_swap_not_leak_attribution():
    trends = Trends()
    for i in range(90):
        assert not trends.add(sample(i*60, host_swap_used=i*100*MIB))
    assert trends.report(89*60)["signals"] == []


def test_sustained_growth_and_retention():
    trends = Trends()
    for i in range(HISTORY+20):
        changes = {"rss_bytes": 200*MIB, "fds": 50} if i >= 70 else {}
        trends.add(sample(i*60, **changes))
    report = trends.report((HISTORY+19)*60)
    assert report["samples"] == HISTORY
    assert report["signals"] == ["backend_fd_growth", "backend_rss_growth"]


@pytest.mark.parametrize("changes,at", [({"pid": 2}, 600), ({"start_ticks": 11}, 600), ({}, 1000), ({}, 480)])
def test_continuity_resets_baseline(changes, at):
    trends = Trends()
    for i in range(10):
        trends.add(sample(i*60))
    assert trends.baseline is not None
    trends.add(sample(at, **changes))
    assert trends.baseline is None and len(trends.samples) == 1


def test_stale_and_unknown():
    trends = Trends()
    for i in range(3):
        trends.add(sample(i*60, effective_ram_available=None))
    assert trends.report(120)["signals"] == ["resource_metrics_unavailable"]
    assert trends.report(300)["state"] == "stale"
    assert trends.report(300)["latest"] is None


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.stopped = False
        self.policy = Policy(allowed=frozenset({"resources.read", "linux.diagnostics.read"}))

    def status(self):
        return {"stopped": self.stopped}


def test_revocation_during_collection():
    guardian = Guardian()
    def collect(*args):
        guardian.epoch += 1
        guardian.stopped = True
        return sample()
    monitor = OperationalMonitor(Path("unused"), guardian, lambda: [], collector=collect, clock=lambda: 0)
    monitor.tick()
    assert monitor.report()["state"] == "paused"
    assert not monitor.trends.samples


def test_disabled_never_collects():
    monitor = OperationalMonitor(Path("unused"), Guardian(), lambda: [], enabled=False,
                                 collector=lambda *a: pytest.fail("disabled probe"))
    monitor.tick()
    assert monitor.report()["state"] == "disabled"


def test_recover_from_unavailable():
    outcomes = iter([OSError(), sample(60)])
    def collect(*args):
        result = next(outcomes)
        if isinstance(result, Exception):
            raise result
        return result
    monitor = OperationalMonitor(Path("unused"), Guardian(), lambda: [], collector=collect, clock=lambda: 60)
    monitor.tick()
    assert monitor.report()["state"] == "unavailable"
    monitor.tick()
    assert monitor.report()["state"] == "observing"


def test_epoch_change_discards_old_evidence():
    guardian = Guardian()
    monitor = OperationalMonitor(Path("unused"), guardian, lambda: [],
                                 collector=lambda *a: sample(), clock=lambda: 0)
    monitor.tick()
    assert monitor.report()["samples"] == 1
    guardian.epoch += 1
    assert monitor.report()["samples"] == 0


def test_lifecycle_and_authenticated_report(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        monitor = app.state.operational_monitor
        assert monitor.thread.is_alive()
        url = "/api/v1/resources/operational-monitor"
        assert client.get(url).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        response = client.get(url)
        assert response.status_code == 200
        assert response.json()["state"] == "warming_up"
    assert not monitor.thread.is_alive()


def test_private_profile_disabled(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "private")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert app.state.operational_monitor.report()["state"] == "disabled"
        assert not app.state.operational_monitor.thread.is_alive()


def test_persistent_monitor_samples_and_guardian(tmp_path):
    from nexus.guardian import RuntimeGuardian
    from nexus.schema import initialize_schema
    path = tmp_path/"nexus.db"
    initialize_schema(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset(
        {"resources.read", "linux.diagnostics.read", "guardian.stop", "guardian.resume"})))
    clock = [0]
    monitor = OperationalMonitor(path, guardian, lambda: [], collector=lambda *a: sample(clock[0]),
                                 clock=lambda: clock[0], history_version="1.0.0",
                                 wall_clock=lambda: 1680000+clock[0])
    for i in range(6):
        clock[0] = i*60
        monitor.tick()
    report = monitor.history_report()
    assert report["state"] == "available"
    assert sum(row["count"] for row in report["items"]) == 2
    guardian.set_stopped(True)
    with pytest.raises(PermissionError):
        monitor.history_report()
    guardian.set_stopped(False)
    clock[0] += 60
    monitor.tick()
    assert len(monitor.history_report()["items"]) == 2


def test_history_endpoint_private_and_auth(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "private")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        url = "/api/v1/resources/operational-history"
        assert client.get(url).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(url).json() == {"state": "disabled", "items": []}
        assert not (tmp_path/"nexus/foundation/operational-history.json").exists()


def test_overlapping_ticks_do_not_collect_twice():
    from threading import Event, Thread
    entered, release=Event(),Event()
    calls=[]
    def collect(*args):
        calls.append(True)
        entered.set()
        assert release.wait(5)
        return sample()
    monitor=OperationalMonitor(Path("unused"),Guardian(),lambda:[],
                               collector=collect,clock=lambda:0)
    thread=Thread(target=monitor.tick)
    thread.start()
    try:
        assert entered.wait(5)
        monitor.tick()
        assert len(calls)==1
    finally:
        release.set()
        thread.join(timeout=5)
    assert not thread.is_alive()
    assert monitor.report()["samples"]==1


def test_collection_lock_released_after_unexpected_exception():
    calls=[]
    def collect(*args):
        calls.append(True)
        if len(calls)==1:
            raise RuntimeError("fixture")
        return sample()
    monitor=OperationalMonitor(Path("unused"),Guardian(),lambda:[],
                               collector=collect,clock=lambda:0)
    with pytest.raises(RuntimeError,match="fixture"):
        monitor.tick()
    monitor.tick()
    assert monitor.report()["samples"]==1
