import asyncio
import json

import httpx
import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.integration_transport import ExternalTransport
from nexus.mcp_adapter import MCPAdapter, PROTOCOL_VERSION

ENDPOINT = "https://example.test/mcp"


class Body(httpx.AsyncByteStream):
    def __init__(self, content=None):
        self.content = content

    async def __aiter__(self):
        if self.content is not None:
            yield json.dumps(self.content).encode()


@pytest.mark.parametrize("failure", [None, "version", "session", "stream", "notification"])
def test_stateless_mcp_handshake(tmp_path, monkeypatch, failure):
    guardian = RuntimeGuardian(
        tmp_path / "guardian.db",
        Policy(approval_required=frozenset({"network.external"})),
    )
    methods = []

    def handler(request):
        assert request.url == httpx.URL(ENDPOINT)
        assert request.method == "POST"
        assert request.headers["Accept"] == "application/json, text/event-stream"
        payload = json.loads(request.content)
        method = payload["method"]
        methods.append(method)
        headers = {"Content-Type": "application/json"}
        if method == "initialize":
            assert "MCP-Protocol-Version" not in request.headers
            assert payload["params"]["protocolVersion"] == PROTOCOL_VERSION
            if failure == "session":
                headers["Mcp-Session-Id"] = "unsupported"
            if failure == "stream":
                headers["Content-Type"] = "text/event-stream"
            result = {
                "protocolVersion": "unsupported" if failure == "version" else PROTOCOL_VERSION,
                "serverInfo": {"name": "fixture", "version": "1.0"},
                "capabilities": {"tools": {}},
            }
        else:
            assert request.headers["MCP-Protocol-Version"] == PROTOCOL_VERSION
            if method == "notifications/initialized":
                assert "id" not in payload
                return httpx.Response(200 if failure == "notification" else 202, stream=Body())
            assert method == "tools/list"
            result = {"tools": []}
        return httpx.Response(
            200, headers=headers,
            stream=Body({"jsonrpc": "2.0", "id": payload["id"], "result": result}),
        )

    client = httpx.AsyncClient
    mock = httpx.MockTransport(handler)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=mock, **kwargs))
    transport = ExternalTransport(ENDPOINT)
    with pytest.raises(PermissionError, match="allowlisted"):
        MCPAdapter(transport, allowed_endpoints=frozenset())
    adapter = MCPAdapter(transport, allowed_endpoints=frozenset({ENDPOINT}))

    def approve():
        return guardian.approve("network.external", ENDPOINT)

    async def check():
        with pytest.raises(RuntimeError, match="not initialized"):
            await adapter.exchange(guardian, None, "tools/list", {}, 1)
        if failure:
            with pytest.raises(ValueError):
                await adapter.initialize(guardian, approve(), approve())
            assert not adapter.initialized
            assert methods[-1] == (
                "notifications/initialized" if failure == "notification" else "initialize"
            )
            return
        await adapter.initialize(guardian, approve(), approve())
        with pytest.raises(ValueError, match="Unsupported MCP method"):
            await adapter.exchange(guardian, None, "tools/call", {}, 1)
        assert await adapter.exchange(guardian, approve(), "tools/list", {}, 1) == {"tools": []}
        assert methods == ["initialize", "notifications/initialized", "tools/list"]

    asyncio.run(check())
