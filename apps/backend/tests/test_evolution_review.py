from contextlib import closing
import json

from fastapi.testclient import TestClient

from nexus.evolution_review import review
from nexus.main import app
from nexus.specialist_evaluation import BOUNDED_SUITE, record


OPTIONS = {"num_predict": 64, "num_ctx": 4096, "num_thread": 2, "temperature": 0, "seed": 42}
METHODOLOGY = {"provider": "ollama", "provider_version": "0.40.19",
               "architecture": "x86_64", "system": "Linux", "elapsed_ms": 1000}


def _run(agent, before, after, *, method=METHODOLOGY, options=OPTIONS):
    store = app.state.agents
    guardian = app.state.core.guardian
    return record(
        store, guardian, agent, store.controls.ticket(agent), guardian.epoch,
        {"name": "baseline:latest", "digest": "a" * 64}, {"name": "candidate:latest", "digest": "b" * 64},
        options, before, after, suite=BOUNDED_SUITE, methodology=method,
        budget_exhausted={"baseline": [False] * 6, "candidate": [False] * 6},
    )


def test_review_recomputes_scores_and_does_not_hide_a_regression(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    endpoint = "/api/v1/evolution/review"
    base = [True, False, False, False, False, False]
    gain = [True, True, False, False, False, False]
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(endpoint).status_code == 401
        client.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        first = _run("planner", base, gain)
        assert client.get(endpoint).json()["comparisons"][0]["comparison_status"] == "incomplete_coverage"
        _run("archivist", base, base)
        _run("reviewer", base, base)
        summary = client.get(endpoint).json()
        assert summary["promotion_status"] == "release_evidence_required"
        assert summary["generation"] == "NX-001"
        assert summary["comparisons"][0]["comparison_status"] == "preliminary_gain"
        assert any(row["id"] == first["id"] for row in summary["comparisons"][0]["runs"])

        loss = _run("planner", base, [False, True, True, False, False, False])
        store = app.state.agents
        with closing(store.connect()) as db, db:
            loss.update(losses=0, better_on_suite=True, candidate_passed=6)
            db.execute("UPDATE specialist_evaluations SET report=? WHERE id=?", (json.dumps(loss), loss["id"]))
        _run("planner", base, gain)
        cohort = review(store)["comparisons"][0]
        assert cohort["comparison_status"] == "regression_observed"
        recorded_loss = next(row for row in cohort["runs"] if row["id"] == loss["id"])
        assert recorded_loss["losses"] == 1 and recorded_loss["candidate_passed"] == 2
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.get(endpoint).status_code == 403


def test_review_separates_versions_and_excludes_legacy_or_changed_profiles(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    all_passed = [True] * 6
    with TestClient(app, base_url="http://127.0.0.1"):
        _run("planner", all_passed, all_passed)
        _run("archivist", all_passed, all_passed, method={**METHODOLOGY, "provider_version": "0.41.0"})
        _run("reviewer", all_passed, all_passed, method=None)
        _run("reviewer", all_passed, all_passed, options={**OPTIONS, "num_thread": 1})
        store = app.state.agents
        summary = review(store)
        assert len(summary["comparisons"]) == 2
        assert summary["disregarded_reports"] == 2
        assert all(item["comparison_status"] == "incomplete_coverage" for item in summary["comparisons"])

        store.controls.set("agent", "planner", False)
        remaining = review(store)
        assert remaining["disregarded_reports"] == 3
        assert len(remaining["comparisons"]) == 1
        assert remaining["comparisons"][0]["specialists"] == ["archivist"]
