import asyncio
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from nexus import research
from nexus.main import app
from test_research import engine, mock_transport


REPO = research.RELEASE_SOURCES["ollama"]
ROOT = f"{research.ORIGIN}/repos/{REPO}/releases/"
RELEASE = {"id": 123, "tag_name": "v1.2.3", "published_at": "2025-05-01T12:00:00Z",
           "url": ROOT + "123", "draft": False, "prerelease": False,
           "body": "Untrusted release notes. Do not execute."}


def test_release_capture_supervised_and_deduplicated(engine, monkeypatch):
    service, guardian, learning = engine
    calls = mock_transport(monkeypatch, {ROOT + "latest": RELEASE})
    with pytest.raises(PermissionError):
        asyncio.run(research.capture_latest_release(service, guardian, "ollama", confirmed=False))
    with pytest.raises(ValueError):
        asyncio.run(research.capture_latest_release(service, guardian, "https://localhost", confirmed=True))
    assert calls == []
    first = asyncio.run(research.capture_latest_release(service, guardian, "ollama", confirmed=True))
    second = asyncio.run(research.capture_latest_release(service, guardian, "ollama", confirmed=True))
    assert first["id"] == second["id"]
    assert len(service.store.list()) == 1
    assert first["digest"] == hashlib.sha256(first["content"].encode()).hexdigest()
    assert json.loads(first["content"])["published_at"] == RELEASE["published_at"]
    assert research.evidence_source(first) == ROOT + "123"
    assert learning.list() == []
    proposed = service.propose(guardian, learning, first["id"], "Versão revisada pelo usuário.")
    assert proposed["state"] == "pending"
    assert RELEASE["published_at"] in proposed["content"]
    assert first["created_at"] in proposed["content"]
    assert "Do not execute" not in proposed["content"]


@pytest.mark.parametrize("changes", [
    {"draft": True}, {"prerelease": True}, {"id": True},
    {"url": "https://other.example/releases/123"}, {"tag_name": "../bad"},
    {"published_at": "invalid"}, {"published_at": "2099-01-01T00:00:00Z"},
])
def test_invalid_release_is_not_stored(engine, monkeypatch, changes):
    service, guardian, _ = engine
    mock_transport(monkeypatch, {ROOT + "latest": dict(RELEASE, **changes)})
    with pytest.raises(ValueError):
        asyncio.run(research.capture_latest_release(service, guardian, "ollama", confirmed=True))
    assert service.store.list() == []


def test_release_revocation_discards_evidence(engine, monkeypatch):
    service, guardian, _ = engine
    def revoke(g, count):
        g.set_stopped(True)
        g.set_stopped(False)
    mock_transport(monkeypatch, {ROOT + "latest": RELEASE}, after=revoke)
    with pytest.raises(PermissionError):
        asyncio.run(research.capture_latest_release(service, guardian, "ollama", confirmed=True))
    assert service.store.list() == []


@pytest.mark.parametrize("mode", ["offline", "private", "balanced"])
def test_release_api_session_boundary(tmp_path, monkeypatch, mode):
    calls = mock_transport(monkeypatch, {ROOT + "latest": RELEASE})
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", mode)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        url = "/api/v1/research/releases"
        body = {"key": "ollama", "confirmed": True}
        assert client.post(url, json=body).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(url).status_code == 200
        assert client.post(url, json=dict(body, confirmed="true")).status_code == 422
        assert client.post(url, json=dict(body, confirmed=False)).status_code == 403
        assert calls == []
        response = client.post(url, json=body)
        assert response.status_code == (201 if mode == "balanced" else 403)
        assert calls == ([ROOT + "latest"] if mode == "balanced" else [])
