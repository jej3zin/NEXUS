from dataclasses import replace
from pathlib import Path
from threading import RLock

from fastapi.testclient import TestClient
from nexus.guardian import Policy
from nexus.main import app
from nexus.operational_monitor import OperationalMonitor, Sample, Trends, MIB
from nexus.operational_investigation import investigate


def sample(at=0, **changes):
    return replace(Sample(at, 1, 10, 100*MIB, 10, 8*1024*MIB, 8*1024*MIB,
                          2*1024*MIB, 20*1024*MIB, 4*1024*MIB, 100, "ok"), **changes)


def test_growth_investigation_quantifies_baseline_without_claiming_leak():
    trends = Trends()
    for i in range(90):
        trends.add(sample(i*60, **({"rss_bytes": 200*MIB, "fds": 50} if i >= 70 else {})))
    result = investigate(trends.report(89*60), list(trends.samples), trends.baseline)
    findings = {row["signal"]: row for row in result["findings"]}
    assert findings["backend_rss_growth"]["evidence"]["delta"] == 100*MIB
    assert findings["backend_fd_growth"]["evidence"]["delta"] == 40
    assert findings["backend_rss_growth"]["cause_state"] == "unconfirmed"
    assert not result["root_cause_confirmed"]
    assert not result["execution_allowed"] and not result["installation_allowed"]


def test_host_pressure_not_attributed_to_backend():
    trends = Trends()
    for i in range(3):
        trends.add(sample(i*60, effective_ram_available=100*MIB))
    result = investigate(trends.report(120), list(trends.samples), trends.baseline)
    evidence = result["findings"][0]["evidence"]
    assert evidence["scope"] == "effective_memory"
    assert evidence["effective_below_host"] is True
    assert evidence["latest"] == 100*MIB


def test_database_investigation_immediate():
    trends = Trends()
    trends.add(sample(database="needs_review"))
    finding = investigate(trends.report(0), list(trends.samples), None)["findings"][0]
    assert finding["signal"] == "database_needs_review"
    assert finding["priority"] == "owner_review"
    assert "verify_recovery_copy" in finding["verification_steps"]


def test_stale_unknown_and_empty_never_claim_cause():
    for state in ("disabled", "paused", "stale", "unavailable", "warming_up"):
        result = investigate({"state": state, "signals": ["disk_low"]}, [sample()], None)
        assert result["findings"] == []
    result = investigate({"state": "needs_review", "signals": ["untrusted_command"]}, [sample()], None)
    assert result["findings"] == []


def test_unknown_metric_preserved():
    trends = Trends()
    for i in range(3):
        trends.add(sample(i*60, tmp_free=None))
    row = investigate(trends.report(120), list(trends.samples), None)["findings"][0]
    assert row["evidence"]["missing"] == ["tmp_free"]


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.policy = Policy(allowed=frozenset({"resources.read", "linux.diagnostics.read"}))
        self.stopped = False

    def status(self):
        return {"stopped": self.stopped}


def test_autonomous_tick_updates_investigation_and_revocation_hides_it():
    guardian = Guardian()
    clock = [0]
    monitor = OperationalMonitor(Path("unused"), guardian, lambda: [],
        collector=lambda *args: sample(clock[0], disk_free=100*MIB), clock=lambda: clock[0])
    for i in range(3):
        clock[0] = i*60
        monitor.tick()
    report = monitor.investigation_report()
    assert report["findings"][0]["signal"] == "disk_low"
    report["findings"].clear()
    assert monitor.investigation_report()["findings"]
    guardian.epoch += 1
    assert monitor.investigation_report()["findings"] == []


def test_stale_investigation_is_not_replayed():
    guardian = Guardian()
    clock = [0]
    monitor = OperationalMonitor(Path("unused"), guardian, lambda: [],
        collector=lambda *args: sample(database="needs_review"), clock=lambda: clock[0])
    monitor.tick()
    assert monitor.investigation_report()["findings"]
    clock[0] = 151
    assert monitor.investigation_report()["state"] == "stale"
    assert not monitor.investigation_report()["findings"]


def test_endpoint_auth_private_and_stop(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "private")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        url = "/api/v1/resources/operational-investigation"
        assert client.get(url).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(url).json()["state"] == "disabled"
        app.state.core.guardian.set_stopped(True)
        assert client.get(url).status_code == 403
