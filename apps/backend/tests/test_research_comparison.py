import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from nexus.integration_transport import ExternalTransport
from nexus.research_comparison import comparison_hints, compare_sources
from nexus.main import app
from test_research import engine


WIKI = {"pages": [{"key": "Ollama", "title": "Ollama", "excerpt": "Ollama local"}]}
GITHUB = {"items": [{"full_name": "ollama/ollama", "private": False,
                     "description": "Ollama local"}]}


def mock_requests(monkeypatch, *, failed=False, revoked=False):
    calls = []

    async def request(self, guardian, approval, **kwargs):
        guardian.require("network.external", scope=self.endpoint, approval=approval,
                         consumer=kwargs["consumer"])
        calls.append(self.endpoint)
        if revoked:
            guardian.set_stopped(True)
            guardian.set_stopped(False)
        if "wikipedia.org" in self.endpoint:
            return WIKI
        if failed:
            raise httpx.ConnectError("simulated failure")
        return GITHUB

    monkeypatch.setattr(ExternalTransport, "request", request)
    return calls


def test_comparison_is_not_verification(engine, monkeypatch):
    service, guardian, learning = engine
    calls = mock_requests(monkeypatch)
    report = asyncio.run(compare_sources(service, guardian, "pt", "Ollama",
                                        ["wikipedia", "github"], confirmed=True))
    assert len(calls) == 2
    assert report["comparison"]["shared_terms"] == [
        {"term": "ollama", "providers": ["github", "wikipedia"]}]
    assert report["comparison"]["verification_status"] == "unverified"
    assert report["comparison"]["independence_established"] is False
    assert report["comparison"]["contradiction_status"] == "not_assessed"
    assert report["persisted"] is False
    assert service.store.list() == []
    assert learning.list() == []


def test_partial_failure_is_explicit(engine, monkeypatch):
    service, guardian, _ = engine
    mock_requests(monkeypatch, failed=True)
    report = asyncio.run(compare_sources(service, guardian, "pt", "Ollama",
                                        ["wikipedia", "github"], confirmed=True))
    assert [batch["status"] for batch in report["batches"]] == ["ok", "unavailable"]
    assert report["comparison"]["shared_terms"] == []
    assert report["comparison"]["successful_sources"] == 1


def test_confirmation_and_validation_before_network(engine, monkeypatch):
    service, guardian, _ = engine
    calls = mock_requests(monkeypatch)
    monkeypatch.delenv("NEXUS_X_BEARER_TOKEN", raising=False)
    with pytest.raises(PermissionError):
        asyncio.run(compare_sources(service, guardian, "pt", "Ollama",
                                    ["wikipedia", "github"], confirmed=False))
    with pytest.raises(PermissionError):
        asyncio.run(compare_sources(service, guardian, "pt", "Ollama",
                                    ["wikipedia", "x"], confirmed=True))
    for providers in (["github"], ["github", "github"], ["github", "invalid"]):
        with pytest.raises(ValueError):
            asyncio.run(compare_sources(service, guardian, "pt", "Ollama",
                                        providers, confirmed=True))
    assert calls == []


def test_revocation_aborts_batch(engine, monkeypatch):
    service, guardian, _ = engine
    calls = mock_requests(monkeypatch, revoked=True)
    with pytest.raises(PermissionError):
        asyncio.run(compare_sources(service, guardian, "pt", "Ollama",
                                    ["wikipedia", "github"], confirmed=True))
    assert len(calls) == 1


def test_generic_adapter_text_does_not_create_overlap():
    batches = [
        {"provider": p, "status": "ok", "results": [
            {"title": "Unrelated", "excerpt": "", "description": "Ollama"}]}
        for p in ("github", "wikipedia")
    ]
    assert comparison_hints("Ollama", batches)["shared_terms"] == []


@pytest.mark.parametrize("mode", ["offline", "private", "balanced"])
def test_comparison_api_guardian_boundary(tmp_path, monkeypatch, mode):
    calls = mock_requests(monkeypatch)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", mode)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        url = "/api/v1/research/compare"
        body = {"providers": ["wikipedia", "github"], "language": "pt",
                "query": "Ollama", "confirmed": True}
        assert api.post(url, json=body).status_code == 401
        api.headers["Authorization"] = "Bearer " + app.state.token
        assert api.post(url, json=dict(body, confirmed="true")).status_code == 422
        assert api.post(url, json=dict(body, confirmed=False)).status_code == 403
        assert calls == []
        result = api.post(url, json=body)
        assert result.status_code == (200 if mode == "balanced" else 403)
        assert len(calls) == (2 if mode == "balanced" else 0)


def test_quality_flags_dates_and_possible_shared_origin():
    shared = "Uma descrição de exemplo suficientemente longa para sinalizar reprodução do mesmo trecho."
    batches = [
        {"provider": "github", "status": "ok", "results": [
            {"title": "Ollama", "excerpt": shared, "reported_at": "2025-01-01T00:00:00Z"}]},
        {"provider": "wikipedia", "status": "ok", "results": [
            {"title": "Ollama", "excerpt": shared}]},
    ]
    report = comparison_hints("Ollama", batches)
    quality = report["evidence_quality"]
    assert quality["candidate_count"] == 2
    assert quality["missing_or_invalid_reported_dates"] == 1
    assert quality["identical_excerpt_source_groups"] == [["github", "wikipedia"]]
    assert report["independence_established"] is False
    assert report["verification_status"] == "unverified"


def test_permission_error_is_not_partial_provider_failure(engine, monkeypatch):
    service, guardian, _ = engine
    calls = []
    async def denied(self, guardian, approval, **kwargs):
        calls.append(self.endpoint)
        raise PermissionError("approval denied without epoch change")
    monkeypatch.setattr(ExternalTransport, "request", denied)
    with pytest.raises(PermissionError):
        asyncio.run(compare_sources(service, guardian, "pt", "Ollama",
                                    ["wikipedia", "github"], confirmed=True))
    assert len(calls) == 1
    assert service.store.list() == []
