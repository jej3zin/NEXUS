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


def test_persistent_registry(tmp_path):
    path=tmp_path/"registry.db"
    registry=Registry(path)
    registry.register(Manifest(id="remote",version="1.0.0",protocol="http",capability="external.read"))
    registry.toggle("memory-search",True)
    restored=Registry(path)
    assert {m["id"] for m in restored.list()}=={"remote","memory-search"}
    assert not any(m["enabled"] for m in restored.list())

def test_credentials(tmp_path):
    from nexus.integration_credentials import read_token
    token=tmp_path/"integration-remote.token"
    token.write_text("example-token")
    token.chmod(0o600)
    assert read_token(tmp_path,"remote")=="example-token"
    token.chmod(0o644)
    with pytest.raises(PermissionError):
        read_token(tmp_path,"remote")


def test_credentials_require_single_link_and_complete_input(tmp_path):
    import os
    from nexus.integration_credentials import read_token
    path = tmp_path / "integration-remote.token"
    path.write_bytes(b"a" * 4096 + b"\r\n")
    path.chmod(0o600)
    assert len(read_token(tmp_path, "remote")) == 4096
    path.write_bytes(b"a" * 4096 + b"\r\nmore")
    with pytest.raises(ValueError):
        read_token(tmp_path, "remote")
    path.write_bytes(b"abc")
    os.link(path, tmp_path / "alias")
    with pytest.raises(PermissionError):
        read_token(tmp_path, "remote")
