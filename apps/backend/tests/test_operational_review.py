from types import SimpleNamespace
import pytest

from nexus.operational_review import review


@pytest.mark.parametrize("state", ["disabled", "paused"])
def test_no_candidate_inspection_when_inactive(state):
    result = review({"state": state}, candidate_reader=lambda: pytest.fail("unexpected read"))
    assert result["local_ci"] == {"state": "not_checked"}
    assert not result["execution_allowed"]


def test_candidate_not_claimed_as_fix():
    candidate = {"state": "review_required", "base": "a"*40, "candidate": "b"*40}
    result = review({"state": "needs_review", "signals": ["backend_rss_growth", "backend_rss_growth"]},
                    candidate_reader=lambda: candidate)
    assert result["local_ci"] == candidate
    assert result["findings"] == [{"signal": "backend_rss_growth",
                                   "review": "backend_memory_trend", "priority": "investigate"}]
    assert not result["owner_review_required"]
    assert not result["execution_allowed"] and not result["installation_allowed"]


def test_integrity_and_pressure_require_review():
    result = review({"state": "needs_review", "signals": ["database_needs_review", "disk_low"]},
                    candidate_reader=lambda: {"state": "unavailable"})
    assert result["owner_review_required"]
    assert len(result["findings"]) == 2


@pytest.mark.parametrize("state", ["stale", "unavailable"])
def test_unavailable_observation_not_treated_as_healthy(state):
    result = review({"state": state}, candidate_reader=lambda: {"state": "stale"})
    assert result["findings"][0]["signal"] == "observation_" + state
    assert not result["execution_allowed"]


def test_unknown_signals_never_become_commands():
    result = review({"state": "needs_review", "signals": ["arbitrary"]},
                    candidate_reader=lambda: {"state": "unavailable"})
    assert result["findings"] == []
    assert not result["installation_allowed"]


def test_authenticated_review_and_revocation(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app
    from nexus import operational_review
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        url = "/api/v1/resources/operational-review"
        assert client.get(url).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(url).status_code == 200
        def revoke(observation):
            app.state.core.guardian.set_stopped(True)
            return {"execution_allowed": False}
        monkeypatch.setattr(operational_review, "review", revoke)
        assert client.get(url).status_code == 403


def test_private_review_does_not_read_local_ci(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app
    from nexus import operational_review
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "private")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        result = client.get("/api/v1/resources/operational-review")
        assert result.status_code == 200
        assert result.json()["local_ci"] == {"state": "not_checked"}
