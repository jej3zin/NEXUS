import asyncio
from urllib.parse import urlsplit, parse_qs

import pytest
from fastapi.testclient import TestClient

from nexus.integration_transport import ExternalTransport
from nexus.research_discovery import candidates, discover
from nexus.main import app
from test_research import engine


RESULT = {"pages": [{"key": "Terra", "title": "Terra",
                     "excerpt": '<span class="searchmatch">Terra</span><script>bad()</script>',
                     "description": "Planeta"}]}


def test_only_fixed_destination_and_encoded_terms():
    transport = ExternalTransport.wikipedia_search("pt", "terra&limit=99")
    url = urlsplit(transport.endpoint)
    assert url.netloc == "pt.wikipedia.org"
    assert url.path == "/w/rest.php/v1/search/page"
    assert parse_qs(url.query) == {"q": ["terra&limit=99"], "limit": ["5"]}
    with pytest.raises(ValueError):
        ExternalTransport("https://pt.wikipedia.org/w/rest.php/v1/search/page?q=earth")
    for lang, query in [("evil.example", "earth"), ("pt", ""), ("pt", "a"*161), ("pt", "a\nb")]:
        with pytest.raises(ValueError):
            ExternalTransport.wikipedia_search(lang, query)


def test_candidates_plain_text_and_bounded():
    assert candidates(RESULT, "pt") == [{"title": "Terra", "source": "https://pt.wikipedia.org/wiki/Terra",
                                        "excerpt": "Terra", "description": "Planeta", "unverified": True}]
    with pytest.raises(ValueError):
        candidates({"pages": RESULT["pages"]*6}, "pt")
    with pytest.raises(ValueError):
        candidates({"pages": [{"title": "bad", "key": "\n"}]}, "pt")


def mock_request(monkeypatch, revoke=False):
    calls = []
    async def request(self, guardian, approval, **kwargs):
        guardian.require("network.external", scope=self.endpoint, approval=approval, consumer=kwargs["consumer"])
        calls.append(self.endpoint)
        if revoke:
            guardian.set_stopped(True)
            guardian.set_stopped(False)
        return RESULT
    monkeypatch.setattr(ExternalTransport, "request", request)
    return calls


def test_discovery_never_persists_or_auto_learns(engine, monkeypatch):
    service, guardian, learning = engine
    calls = mock_request(monkeypatch)
    with pytest.raises(PermissionError):
        asyncio.run(discover(service, guardian, "pt", "terra", confirmed=False))
    assert calls == []
    result = asyncio.run(discover(service, guardian, "pt", "terra", confirmed=True))
    assert len(calls) == 1
    assert result["requires_verification"] is True
    assert result["persisted"] is False
    assert service.store.list() == []
    assert learning.list() == []


def test_discovery_revocation(engine, monkeypatch):
    service, guardian, _ = engine
    mock_request(monkeypatch, revoke=True)
    with pytest.raises(PermissionError):
        asyncio.run(discover(service, guardian, "pt", "terra", confirmed=True))


@pytest.mark.parametrize("mode", ["offline", "private", "balanced"])
def test_discovery_api_boundary(tmp_path, monkeypatch, mode):
    calls = mock_request(monkeypatch)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", mode)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        url = "/api/v1/research/discover"
        body = {"language": "pt", "query": "terra", "confirmed": True}
        assert api.post(url, json=body).status_code == 401
        api.headers["Authorization"] = "Bearer " + app.state.token
        assert api.post(url, json=dict(body, confirmed="true")).status_code == 422
        assert api.post(url, json=dict(body, confirmed=False)).status_code == 403
        assert calls == []
        result = api.post(url, json=body)
        assert result.status_code == (200 if mode == "balanced" else 403)
        assert len(calls) == (1 if mode == "balanced" else 0)
