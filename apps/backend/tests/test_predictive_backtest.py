from copy import deepcopy

from fastapi.testclient import TestClient
import pytest

from nexus.main import app
from nexus.predictive_backtest import Backtest, evaluate_backtest


def forecast(case_id="example"):
    return {
        "case_id": case_id,
        "cutoff": "2026-01-01T10:00:00Z",
        "horizon": "2026-01-02T10:00:00Z",
        "probability": 0.75,
        "observations": [{
            "source": "local-log",
            "observed_at": "2026-01-01T09:00:00Z",
            "available_at": "2026-01-01T10:00:00Z",
            "value": True,
        }],
        "outcome": {"value": True, "observed_at": "2026-01-02T12:00:00Z"},
    }


def payload(*cases):
    return {"as_of": "2026-01-03T00:00:00Z", "cohort": "projects", "cases": list(cases)}


def test_backtest_excludes_future_availability_before_scoring():
    late = deepcopy(forecast("late"))
    late["observations"][0]["available_at"] = "2026-01-01T10:00:01Z"
    result = evaluate_backtest(Backtest.model_validate(payload(*[forecast(str(i)) for i in range(20)], late)))
    assert result["submitted"] == 21
    assert result["excluded"] == [{"case_id": "late", "reason": "observation_unavailable_at_cutoff"}]
    assert result["metrics"]["count"] == 20
    assert result["metrics"]["brier"] == pytest.approx(0.0625)


def test_backtest_abstains_on_missing_revoked_and_out_of_window_data():
    early = forecast("early")
    early["outcome"]["observed_at"] = "2026-01-02T09:00:00Z"
    future = forecast("future")
    future["outcome"]["observed_at"] = "2026-01-03T00:00:01Z"
    revoked = forecast("revoked")
    revoked["observations"][0]["source"] = "revoked"
    result = evaluate_backtest(Backtest.model_validate({
        **payload(early, future, revoked, dict(forecast(), observations=[])),
        "revoked_sources": ["revoked"],
    }))
    assert [row["reason"] for row in result["excluded"]] == [
        "outcome_before_horizon", "outcome_not_available", "revoked_source", "missing_observations",
    ]
    assert result["metrics"]["status"] == "abstain"
    assert result["metrics"]["brier"] is None


def test_backtest_endpoint_requires_local_auth_guardian_and_zoned_dates(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    route = "/api/v1/cognition/backtest"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.post(route, json=payload(forecast())).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.post(route, json=payload(forecast())).json()["metrics"]["status"] == "abstain"
        assert client.post(route, json=payload(*[forecast() for _ in range(20)])).status_code == 422
        naive = dict(forecast(), cutoff="2026-01-01T10:00:00")
        assert client.post(route, json=payload(naive)).status_code == 422
        app.state.core.guardian.set_stopped(True)
        assert client.post(route, json=payload(forecast())).status_code == 403
