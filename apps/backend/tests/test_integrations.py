import pytest
from pydantic import ValidationError
from nexus.integrations import Registry, Manifest
from nexus.integration_transport import ExternalTransport

def test_default_disabled():
    registry=Registry()
    assert registry.list()[0]["enabled"] is False

def test_external_disabled():
    registry=Registry()
    registry.register(Manifest(id="remote",version="1.0.0",protocol="mcp",capability="external.read"))
    with pytest.raises(PermissionError):
        registry.toggle("remote",True)

def test_invalid_manifest():
    with pytest.raises(ValidationError):
        Manifest(id="../bad",version="1.0.0",protocol="builtin",capability="memory.search")

def test_duplicate():
    registry=Registry()
    with pytest.raises(ValueError):
        registry.register(Manifest(id="memory-search",version="1.0.0",protocol="builtin",capability="memory.search"))

@pytest.mark.parametrize("url",["http://example.com","https://user:pass@example.com","https://example.com/?secret=x"])
def test_invalid_endpoint(url):
    with pytest.raises(ValueError):
        ExternalTransport(url)
