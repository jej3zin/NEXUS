import copy

import pytest
from fastapi.testclient import TestClient
from nexus.technology_registry import Catalog, inventory


def test_inventory_preserves_ten_candidates():
    result = inventory()

    assert len(result["technologies"]) == 10

    assert {item["id"] for item in result["technologies"]} == {
        "ollama", "llama-cpp", "localai", "opencode",
        "aider", "goose", "crewai", "anythingllm",
        "open-webui", "flowise"
    }

    assert all(
        not item["enabled"]
        and not item["license_verified"]
        and not item["security_reviewed"]
        for item in result["technologies"]
    )


@pytest.mark.parametrize("field", [
    "enabled", "license_verified", "security_reviewed"
])
def test_inventory_cannot_grant_authority(field):
    result = copy.deepcopy(inventory())
    result["technologies"][0][field] = True

    with pytest.raises(ValueError):
        Catalog.model_validate(result)


def test_duplicate_technology_rejected():
    result = inventory()
    result["technologies"].append(result["technologies"][0])

    with pytest.raises(ValueError):
        Catalog.model_validate(result)


def test_catalog_http_authorization(tmp_path, monkeypatch):
    from nexus.main import app

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = "/api/v1/integrations/technologies"

    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(path).status_code == 401

        client.headers["Authorization"] = "Bearer " + app.state.token

        response = client.get(path)

        assert response.status_code == 200
        assert len(response.json()["technologies"]) == 10
        assert client.post(path, json={}).status_code == 405

        app.state.core.guardian.set_stopped(True)

        assert client.get(path).status_code == 403


def test_technology_review_migration(tmp_path):
    import sqlite3
    from nexus.schema import initialize_schema, check_schema, SCHEMA_VERSION

    path = tmp_path / "migration.db"
    initialize_schema(path)

    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE technology_reviews")
        db.execute("UPDATE schema_version SET version=13")
        db.execute("INSERT INTO autonomy_reviews VALUES (1, '{}')")

    initialize_schema(path)
    check_schema(path)

    with sqlite3.connect(path) as db:
        assert db.execute(
            "SELECT version FROM schema_version"
        ).fetchone() == (SCHEMA_VERSION,)

        assert db.execute(
            "SELECT * FROM autonomy_reviews"
        ).fetchall() == [(1, "{}")]


def test_review_lifecycle_and_no_activation(tmp_path, monkeypatch):
    from nexus.main import app

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))

    base = "/api/v1/integrations/technologies"

    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token

        item = client.get(base).json()["technologies"][0]

        body = {
            "technology": item["id"],
            "digest": item["digest"],
            "expected_event": 0,
            "state": "in_review",
            "rationale": "Synthetic local review",
            "confirmed": False
        }

        assert client.post(base + "/review", json=body).status_code == 403

        body["confirmed"] = True

        assert client.post(base + "/review", json={
            **body, "state": "reviewed"
        }).status_code == 409

        result = client.post(base + "/review", json=body)

        assert result.status_code == 201
        assert result.json()["activation_allowed"] is False

        assert client.post(base + "/review", json=body).status_code == 409

        body["expected_event"] = result.json()["event"]
        body["state"] = "reviewed"

        result = client.post(base + "/review", json=body)

        assert result.status_code == 201

        updated = client.get(base).json()["technologies"][0]

        assert updated["review_state"] == "reviewed"
        assert updated["enabled"] is False
        assert updated["license_verified"] is False
        assert updated["security_reviewed"] is False

        body["expected_event"] = result.json()["event"]
        body["state"] = "revoked"

        result = client.post(base + "/review", json=body)

        assert result.status_code == 201

        history = client.get(
            base + "/" + item["id"] + "/history"
        ).json()["items"]

        assert [row["state"] for row in history] == [
            "revoked", "reviewed", "in_review"
        ]

        app.state.core.guardian.set_stopped(True)

        assert client.post(base + "/review", json=body).status_code == 403
