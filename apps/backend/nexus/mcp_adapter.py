"""Minimal stateless JSON MCP client; SSE and session transports are unsupported."""
class MCPAdapter:
    def __init__(self, transport):
        self.transport=transport

    async def exchange(self, guardian, approval, method, params, request_id):
        if method not in {"initialize","tools/list","tools/call"}:
            raise ValueError("Unsupported method")
        response=await self.transport.request(guardian,approval,{"jsonrpc":"2.0","id":request_id,"method":method,"params":params})
        if not isinstance(response,dict) or response.get("jsonrpc")!="2.0" or response.get("id")!=request_id or "error" in response or "result" not in response:
            raise ValueError("Invalid MCP response")
        return response["result"]
