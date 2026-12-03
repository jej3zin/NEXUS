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


@pytest.mark.parametrize("protocol", ["builtin", "http", "mcp"])
@pytest.mark.parametrize("capability", ["memory.search", "external.read"])
def test_sdk_manifest_matches_registry(protocol, capability):
    import json
    from pathlib import Path
    from jsonschema import Draft202012Validator

    sdk = Path(__file__).resolve().parents[3] / "packages/sdk/integrations"
    schema = json.loads((sdk / "manifest.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    payload = {
        "id": "example-catalog",
        "version": "1.0.0",
        "protocol": protocol,
        "capability": capability,
    }
    accepted = (protocol == "builtin") == (capability == "memory.search")
    assert Draft202012Validator(schema).is_valid(payload) == accepted
    registry = Registry()
    manifest = Manifest.model_validate(payload)
    if accepted:
        registry.register(manifest)
        assert registry.list()[-1] == dict(payload, enabled=False)
    else:
        with pytest.raises(ValueError, match="Invalid capability"):
            registry.register(manifest)

@pytest.mark.parametrize("url", [
    "http://example.com",
    "https://user:pass@example.com",
    "https://@example.com",
    "https://example.com/?secret=x",
    "https://example.com/?",
    "https://example.com/#",
    "https://example.com/\\other",
    "https://example.com/\tpath",
])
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


def test_builtin_permissions(tmp_path):
    from nexus.guardian import RuntimeGuardian, Policy
    from nexus.memory import MemoryStore
    path=tmp_path/"nexus.db"
    memory=MemoryStore(path)
    memory.initialize()
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({"integrations.invoke","memory.read","guardian.stop"})))
    registry=Registry()
    with pytest.raises(PermissionError):
        registry.invoke("memory-search","example",memory,guardian)
    registry.toggle("memory-search",True)
    assert registry.invoke("memory-search","example",memory,guardian)==[]
    guardian.set_stopped(True)
    with pytest.raises(PermissionError):
        registry.invoke("memory-search","example",memory,guardian)


def test_external_approval_single_use(tmp_path):
    from nexus.guardian import RuntimeGuardian, Policy
    guardian=RuntimeGuardian(tmp_path/"guardian.db",Policy(approval_required=frozenset({"network.external"})))
    endpoint="https://api.github.com"
    approval=guardian.approve("network.external",endpoint)
    guardian.require("network.external",scope=endpoint,approval=approval)
    with pytest.raises(PermissionError):
        guardian.require("network.external",scope=endpoint,approval=approval)

def test_external_approval_scope(tmp_path):
    from nexus.guardian import RuntimeGuardian, Policy
    guardian=RuntimeGuardian(tmp_path/"guardian.db",Policy(approval_required=frozenset({"network.external"})))
    approval=guardian.approve("network.external","https://api.github.com")
    with pytest.raises(PermissionError):
        guardian.require("network.external",scope="https://example.com",approval=approval)


def test_http_transport_mock(tmp_path, monkeypatch):
    import asyncio
    import httpx
    from nexus.guardian import RuntimeGuardian, Policy
    guardian=RuntimeGuardian(tmp_path/"guardian.db",Policy(approval_required=frozenset({"network.external"})))
    endpoint="https://api.github.com"
    original=httpx.AsyncClient
    class Stream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"ok":true}'
    def handler(request):
        assert request.url == httpx.URL(endpoint)
        assert request.url.raw_path == b"/"
        assert request.method=="GET"
        return httpx.Response(200,stream=Stream())
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kw: original(transport=httpx.MockTransport(handler),**kw))
    transport=ExternalTransport(endpoint)
    approval=guardian.approve("network.external",endpoint)
    assert asyncio.run(transport.request(guardian,approval))=={"ok":True}
    with pytest.raises(PermissionError):
        asyncio.run(transport.request(guardian,approval))


def test_http_transport_rejects_oversized_response(tmp_path, monkeypatch):
    import asyncio
    import httpx
    from nexus.guardian import Policy, RuntimeGuardian

    class OversizedStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'"' + b"x" * 65536 + b'"'

    endpoint = "https://api.github.com"
    guardian = RuntimeGuardian(
        tmp_path / "guardian.db",
        Policy(approval_required=frozenset({"network.external"})),
    )
    client = httpx.AsyncClient
    mock = httpx.MockTransport(
        lambda request: httpx.Response(200, stream=OversizedStream())
    )
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=mock, **kwargs))

    approval = guardian.approve("network.external", endpoint)
    with pytest.raises(ValueError, match="Response too large"):
        asyncio.run(ExternalTransport(endpoint).request(guardian, approval))


def test_http_transport_revocation_cancels_pending_request(tmp_path, monkeypatch):
    import asyncio
    import httpx
    from nexus.guardian import Policy, RuntimeGuardian

    endpoint = "https://api.github.com"
    guardian = RuntimeGuardian(
        tmp_path / "guardian.db",
        Policy(
            allowed=frozenset({"guardian.stop"}),
            approval_required=frozenset({"network.external"}),
        ),
    )
    client = httpx.AsyncClient

    async def check_revocation():
        entered = asyncio.Event()
        cancelled = asyncio.Event()

        async def handler(request):
            entered.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                cancelled.set()
                raise

        mock = httpx.MockTransport(handler)
        monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=mock, **kwargs))
        approval = guardian.approve("network.external", endpoint)
        transport = ExternalTransport(endpoint)

        async def expect_revocation():
            with pytest.raises(PermissionError, match="Revoked"):
                await transport.request(guardian, approval)

        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(expect_revocation())
            await asyncio.wait_for(entered.wait(), timeout=2)
            guardian.set_stopped(True)

        assert cancelled.is_set()

    asyncio.run(asyncio.wait_for(check_revocation(), timeout=5))


def test_github_route_requires_confirmation_and_handles_timeout(tmp_path, monkeypatch):
    import httpx
    from fastapi.testclient import TestClient
    from nexus.main import app

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.delenv("NEXUS_GITHUB_AUTH", raising=False)
    requests = []

    class Stream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"ok":true}'

    def handler(request):
        requests.append(request)
        assert request.url == httpx.URL("https://api.github.com")
        assert request.method == "GET"
        assert "Authorization" not in request.headers
        if len(requests) == 2:
            raise httpx.ReadTimeout("mock timeout", request=request)
        return httpx.Response(200, stream=Stream())

    client = httpx.AsyncClient
    mock = httpx.MockTransport(handler)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=mock, **kwargs))
    route = "/api/v1/integrations/github-public/read"
    with TestClient(app, base_url="http://127.0.0.1") as api:
        assert api.post(route, json={"confirmed": True}).status_code == 401
        api.headers["Authorization"] = "Bearer " + app.state.token
        assert api.post(route, json={"confirmed": False}).status_code == 403
        assert api.post(route, json={"confirmed": True, "url": "https://example.test"}).status_code == 422
        assert not requests

        response = api.post(route, json={"confirmed": True})
        assert response.status_code == 200
        assert response.json() == {"ok": True}
        assert api.post(route, json={"confirmed": True}).status_code == 503

        assert api.post("/api/v1/guardian/stop").status_code == 200
        assert api.post(route, json={"confirmed": True}).status_code == 403
        assert len(requests) == 2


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


@pytest.mark.parametrize("change", ["stop", "stop_resume", "disable", "disable_enable", "policy"])
def test_builtin_discards_result_after_revocation(tmp_path, change):
    from nexus.guardian import RuntimeGuardian, Policy
    path=tmp_path/"guardian.db"
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({
        "integrations.invoke","memory.read","guardian.stop","guardian.resume"})))
    registry=Registry()
    registry.toggle("memory-search",True)
    class Memory:
        def search(self,query,limit):
            if change in {"stop","stop_resume"}:
                guardian.set_stopped(True)
                if change=="stop_resume":
                    guardian.set_stopped(False)
            elif change in {"disable","disable_enable"}:
                registry.toggle("memory-search",False)
                if change=="disable_enable":
                    registry.toggle("memory-search",True)
            else:
                guardian.policy=Policy(allowed=frozenset({"integrations.invoke"}))
            return [{"content":"private"}]
    with pytest.raises(PermissionError):
        registry.invoke("memory-search","example",Memory(),guardian)
    assert not registry.invocation.locked()


def test_builtin_rejects_concurrent_invocation_and_recovers(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from nexus.guardian import RuntimeGuardian, Policy
    from nexus.integrations import PluginBusy
    guardian=RuntimeGuardian(tmp_path/"guardian.db",Policy(allowed=frozenset({"integrations.invoke","memory.read"})))
    registry=Registry()
    registry.toggle("memory-search",True)
    entered, release = Event(), Event()
    class Memory:
        def search(self,query,limit):
            entered.set()
            assert release.wait(5)
            return []
    memory=Memory()
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending=pool.submit(registry.invoke,"memory-search","one",memory,guardian)
        try:
            assert entered.wait(5)
            with pytest.raises(PluginBusy):
                registry.invoke("memory-search","two",memory,guardian)
        finally:
            release.set()
        assert pending.result(timeout=5)==[]
    assert registry.invoke("memory-search","three",memory,guardian)==[]


def test_builtin_releases_capacity_after_read_failure(tmp_path):
    from nexus.guardian import RuntimeGuardian, Policy
    guardian=RuntimeGuardian(tmp_path/"guardian.db",Policy(allowed=frozenset({"integrations.invoke","memory.read"})))
    registry=Registry()
    registry.toggle("memory-search",True)
    class Memory:
        def search(self,query,limit):
            raise RuntimeError("read failed")
    with pytest.raises(RuntimeError,match="read failed"):
        registry.invoke("memory-search","example",Memory(),guardian)
    assert not registry.invocation.locked()


def test_builtin_api_busy_status(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    with TestClient(app,base_url="http://127.0.0.1") as api:
        api.headers["Authorization"]="Bearer "+app.state.token
        route="/api/v1/integrations/memory-search"
        assert api.post(route+"/toggle",json={"enabled":True}).status_code==200
        with app.state.integrations.invocation:
            assert api.post(route+"/invoke",json={"query":"example"}).status_code==429
        assert api.post(route+"/invoke",json={"query":"example"}).status_code==200
