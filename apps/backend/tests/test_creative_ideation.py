from fastapi.testclient import TestClient

from nexus.main import app

ROUTE = "/api/v1/cognition/ideation"


def test_ideation_returns_distinct_perspectives_without_storing_data(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        data = {"goal": "  Organizar notas  ", "constraints": ["  Sem rede  "]}
        response = client.post(ROUTE, json=data)
        assert response.status_code == 200
        result = response.json()
        assert result["goal"] == "Organizar notas"
        assert result["constraints"] == ["Sem rede"]
        assert {item["id"] for item in result["perspectives"]} == {
            "simplify", "recombine", "invert",
        }
        assert all(item["question"] and item["review"] for item in result["perspectives"])
        assert app.state.memory.export() == []


def test_ideation_validates_limits_and_guardian(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        goal = {"goal": "Organizar notas"}
        assert client.post(ROUTE, json=goal).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        for invalid in (
            {"goal": "  "}, {"goal": "x" * 501},
            {**goal, "constraints": ["x"] * 6},
            {**goal, "constraints": ["x" * 201]},
            {**goal, "execute": True},
        ):
            assert client.post(ROUTE, json=invalid).status_code == 422
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.post(ROUTE, json=goal).status_code == 403
