from operational_smoke import ready_sample, verify_history, isolated_environment
import pytest


def observed():
    return {"state": "observing", "samples": 2, "latest": {
        "database": "ok", "desktop_state": "observed",
        "rss_bytes": 100, "fds": 10, "backend_tree_rss_bytes": 100,
        "backend_tree_fds": 10, "backend_tree_processes": 1,
        "desktop_tree_rss_bytes": 200, "desktop_tree_fds": 20,
        "desktop_tree_processes": 2}}


def test_requires_periodic_complete_observation():
    row = observed()
    assert ready_sample(row, 2)
    assert not ready_sample(row, 3)
    row["latest"]["desktop_state"] = "unavailable"
    assert not ready_sample(row, 2)


@pytest.mark.parametrize("key,value", [
    ("database", "needs_review"), ("desktop_tree_rss_bytes", None),
    ("desktop_tree_processes", 0), ("backend_tree_fds", True)])
def test_unhealthy_or_unknown_metrics_fail(key, value):
    row = observed()
    row["latest"][key] = value
    assert not ready_sample(row, 2)


def test_history_requires_desktop_evidence():
    with pytest.raises(RuntimeError):
        verify_history([])
    with pytest.raises(RuntimeError):
        verify_history([{"count": 1, "metrics": {"desktop_tree_rss_bytes": None}}])
    verify_history([{"count": 1, "metrics": {"desktop_tree_rss_bytes": [10, 20]}}])


def test_environment_drops_inherited_profile_and_proxy(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", "/external")
    monkeypatch.setenv("HTTP_PROXY", "http://example.invalid")
    monkeypatch.setenv("NEXUS_PROFILE_LAUNCHER", "1:1")
    env = isolated_environment(tmp_path)
    assert env["XDG_DATA_HOME"] == str(tmp_path/"data")
    assert "HTTP_PROXY" not in env and "NEXUS_PROFILE_LAUNCHER" not in env
