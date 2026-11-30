from fastapi.testclient import TestClient

from nexus.main import app

ROUTE = "/api/v1/projects/autonomy-preview"
PROPOSAL = {
    "objective": "Revisar manual de instalação",
    "budget_minutes": 30,
    "steps": [{"kind": "review", "minutes": 10}, {"kind": "document", "minutes": 20}],
}


def test_only_previews_budget_and_creates_no_project(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        result = client.post(ROUTE, json=PROPOSAL)
        assert result.status_code == 200
        body = result.json()
        assert body["status"] == "needs_review"
        assert body["estimated_minutes"] == 30
        assert [step["kind"] for step in body["steps"]] == ["review", "document"]
        assert all(step["review_question"] for step in body["steps"])
        assert client.post(ROUTE, json=dict(PROPOSAL, budget_minutes=29)).json()["status"] == "over_budget"
        assert client.get("/api/v1/projects").json() == []


def test_preview_requires_guardian_and_rejects_unstructured_actions(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.post(ROUTE, json=PROPOSAL).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        for invalid in (
            dict(PROPOSAL, steps=[{"kind": "shell", "minutes": 1}]),
            dict(PROPOSAL, steps=[{"kind": "review", "minutes": 1, "command": "test"}]),
            dict(PROPOSAL, steps=[{"kind": "review", "minutes": 1}] * 2),
            dict(PROPOSAL, budget_minutes=True),
            dict(PROPOSAL, budget_minutes=121),
        ):
            assert client.post(ROUTE, json=invalid).status_code == 422
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.post(ROUTE, json=PROPOSAL).status_code == 403


def test_review_revision_persists_and_restore_appends(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    url = "/api/v1/projects/autonomy-review"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(url).json() is None
        entry = {"proposal": PROPOSAL, "expected_revision": 0, "confirmed": True}
        assert client.post(url, json=dict(entry, confirmed=False)).status_code == 403
        over_budget = dict(PROPOSAL, budget_minutes=1)
        assert client.post(url, json=dict(entry, proposal=over_budget)).status_code == 409
        assert client.post(url, json=entry).json()["revision"] == 1
        assert client.post(url, json=entry).status_code == 409
        new = dict(PROPOSAL, objective="Atualizar manual")
        assert client.post(url, json=dict(entry, proposal=new, expected_revision=1)).json()["revision"] == 2

    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(url).json() == {"revision": 2, "proposal": new}
        restore = {"revision": 1, "expected_revision": 2, "confirmed": True}
        assert client.post(url, json=restore).json() == {"revision": 3, "proposal": PROPOSAL}
        assert client.post(url, json=restore).status_code == 409
        assert client.get("/api/v1/projects").json() == []
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.get(url).status_code == 403
        assert client.post(url, json=dict(restore, expected_revision=3)).status_code == 403
