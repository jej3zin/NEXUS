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
