"""Internal client for allowlisted, stateless MCP over HTTPS with JSON responses."""

from nexus.integration_transport import ExternalTransport

PROTOCOL_VERSION = "2025-03-26"


class MCPAdapter:
    def __init__(self, transport: ExternalTransport, *, allowed_endpoints: frozenset[str]):
        if transport.endpoint not in allowed_endpoints:
            raise PermissionError("MCP endpoint is not allowlisted")
        self.transport = transport
        self.initialized = False

    async def initialize(self, guardian, approval, notification_approval):
        self.initialized = False
        result = await self._request(
            guardian,
            approval,
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "NEXUS", "version": "0.8.0"},
            },
            request_id="initialize",
            version="",
        )
        if not isinstance(result, dict) or result.get("protocolVersion") != PROTOCOL_VERSION:
            raise ValueError("Unsupported MCP protocol version")
        if not isinstance(result.get("capabilities"), dict) or not isinstance(result.get("serverInfo"), dict):
            raise ValueError("Invalid MCP server metadata")
        await self.transport.request(
            guardian,
            notification_approval,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            mcp_version=PROTOCOL_VERSION,
        )
        self.initialized = True
        return result

    async def exchange(self, guardian, approval, method, params, request_id):
        if method != "tools/list":
            raise ValueError("Unsupported MCP method")
        if not self.initialized:
            raise RuntimeError("MCP client has not initialized")
        return await self._request(guardian, approval, method, params, request_id, PROTOCOL_VERSION)

    async def _request(self, guardian, approval, method, params, request_id, version):
        if type(request_id) not in (str, int):
            raise ValueError("Invalid MCP request ID")
        response = await self.transport.request(
            guardian,
            approval,
            {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params},
            mcp_version=version,
        )
        if (
            not isinstance(response, dict)
            or response.get("jsonrpc") != "2.0"
            or type(response.get("id")) is not type(request_id)
            or response["id"] != request_id
            or "error" in response
            or "result" not in response
        ):
            raise ValueError("Invalid MCP response")
        return response["result"]
