from fastapi.testclient import TestClient
from nexus.main import app
from nexus.operational_review import alert_snapshot

MIB = 1024 * 1024


def test_alerts_only_owner_signals():
    report = {"state": "needs_review", "samples": 3,
              "signals": ["disk_low", "backend_rss_growth", "disk_low"],
              "latest": {"disk_free": 100 * MIB}}
    assert alert_snapshot(report)["active"] == ["disk_low"]


def test_unavailable_or_warming_never_clear():
    for state in ("disabled", "paused", "stale", "unavailable", "warming_up"):
        assert alert_snapshot({"state": state}) == {"state": state, "active": [], "cleared": []}
    assert not alert_snapshot({"state": "observing", "samples": 2, "latest": {"database": "ok"}})["cleared"]


def test_recovery_requires_known_healthy_metric():
    report = {"state": "observing", "samples": 3, "signals": [],
              "latest": {"database": "ok", "disk_free": 1024 * MIB, "tmp_free": None}}
    assert alert_snapshot(report)["cleared"] == ["database_needs_review", "database_unavailable", "disk_low"]
    report["signals"] = ["disk_low"]
    assert "disk_low" not in alert_snapshot(report)["cleared"]


def test_database_problem_immediate():
    assert alert_snapshot({"state": "needs_review", "samples": 1,
        "signals": ["database_needs_review"], "latest": {"database": "needs_review"}})["active"] == ["database_needs_review"]


def test_endpoint_auth_private_and_guardian(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "private")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        url = "/api/v1/resources/operational-alerts"
        assert client.get(url).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(url).json() == {"state": "disabled", "active": [], "cleared": []}
        app.state.core.guardian.set_stopped(True)
        assert client.get(url).status_code == 403
