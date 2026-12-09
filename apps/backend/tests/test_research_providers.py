from urllib.parse import urlsplit, parse_qs

import pytest

from nexus.integration_transport import ExternalTransport
from nexus.research_discovery import other_candidates, provider_catalog


def test_sources_and_local_credentials(monkeypatch):
    monkeypatch.delenv("NEXUS_X_BEARER_TOKEN", raising=False)
    monkeypatch.delenv("NEXUS_YOUTUBE_API_KEY", raising=False)
    catalog = {item["key"]: item for item in provider_catalog()}
    assert set(catalog) == {"wikipedia", "github", "x", "youtube"}
    assert catalog["github"]["configured"]
    assert not catalog["x"]["configured"]
    assert not catalog["youtube"]["configured"]
    for key in ("x", "youtube"):
        with pytest.raises(PermissionError):
            ExternalTransport.source_search(key, "pt", "nexus")
    monkeypatch.setenv("NEXUS_X_BEARER_TOKEN", "fixture-x-secret")
    monkeypatch.setenv("NEXUS_YOUTUBE_API_KEY", "fixture-youtube-secret")
    for key, host, secret in [
        ("github", "api.github.com", None),
        ("x", "api.x.com", "fixture-x-secret"),
        ("youtube", "www.googleapis.com", "fixture-youtube-secret"),
    ]:
        transport = ExternalTransport.source_search(key, "pt", "nexus&limit=99")
        url = urlsplit(transport.endpoint)
        assert url.netloc == host
        assert "limit" not in parse_qs(url.query)
        assert "nexus&limit=99" in [v[0] for v in parse_qs(url.query).values()]
        if secret:
            assert secret not in transport.endpoint
            assert secret in str(transport.search_headers)
    assert "fixture" not in str(provider_catalog())


def test_candidates():
    gh = other_candidates({"items": [{"full_name": "example/repo", "private": False,
                                       "description": "demo", "updated_at": "2025-01-01T00:00:00Z"}]}, "github")
    assert gh[0]["source"] == "https://github.com/example/repo"
    assert gh[0]["date_kind"] == "updated"
    with pytest.raises(ValueError):
        other_candidates({"items": [{"full_name": "example/repo", "private": True}]}, "github")
    assert other_candidates({"meta": {"result_count": 0}}, "x") == []
    posts = other_candidates({"data": [{"id": "123", "text": "demo"}]}, "x")
    assert posts[0]["source"] == "https://x.com/i/web/status/123"
    videos = other_candidates({"items": [{"id": {"videoId": "abcdefghijk"},
                                         "snippet": {"title": "Demo", "description": "tutorial",
                                                     "channelTitle": "Example"}}]}, "youtube")
    assert videos[0]["source"] == "https://www.youtube.com/watch?v=abcdefghijk"
    assert all(result[0]["unverified"] for result in (gh, posts, videos))
    with pytest.raises(ValueError):
        other_candidates({"items": [{"id": {"videoId": "https://invalid"}, "snippet": {}}]}, "youtube")
