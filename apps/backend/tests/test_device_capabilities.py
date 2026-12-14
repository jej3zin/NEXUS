from fastapi.testclient import TestClient


def test_sensor_guardian_boundary(tmp_path, monkeypatch):
    from nexus.main import app

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))

    action = "sensor.environment.read"
    route = "/api/v1/guardian/local-input"

    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.post(route, json={
            "action": action
        }).status_code == 401

        client.headers["Authorization"] = "Bearer " + app.state.token

        response = client.post(route, json={"action": action})

        assert response.status_code == 200
        assert response.json()["allowed"] is True

        app.state.core.guardian.set_stopped(True)

        assert client.post(route, json={
            "action": action
        }).status_code == 403

        assert client.get(route + "/state", params={
            "action": action
        }).json()["allowed"] is False
