"""Explicitly configured HTTPS read-only transport; never accepts URLs from tool arguments."""
import asyncio
import json
import httpx
from urllib.parse import urlsplit

class ExternalTransport:
    def __init__(self, endpoint: str, token: str | None = None):
        if any(character.isspace() or ord(character) < 32 or character == "\\" for character in endpoint):
            raise ValueError("Invalid HTTPS endpoint")
        url = urlsplit(endpoint)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username is not None
            or url.password is not None
            or "?" in endpoint
            or "#" in endpoint
        ):
            raise ValueError("HTTPS endpoint required")
        self.endpoint = endpoint
        self.token = token

    async def request(self, guardian, approval, payload=None, *, mcp_version=None, text_response=False, consumer="controller"):
        with guardian.lock:
            guardian.require("network.external", scope=self.endpoint, approval=approval, consumer=consumer)
            epoch = guardian.epoch
        if text_response and (payload is not None or mcp_version is not None or self.token):
            raise ValueError("Text transport requires anonymous GET")
        headers = {"Accept": "text/plain, text/html" if text_response else "application/json", "Accept-Encoding": "identity"}
        is_mcp = mcp_version is not None
        notification = is_mcp and "id" not in payload
        if is_mcp:
            headers["Accept"] = "application/json, text/event-stream"
            if mcp_version:
                headers["MCP-Protocol-Version"] = mcp_version
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        async def exchange():
            async with asyncio.timeout(10):
                async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=5) as client:
                    async with client.stream("GET" if payload is None else "POST", self.endpoint, headers=headers, json=payload) as response:
                        response.raise_for_status()
                        if is_mcp and "mcp-session-id" in response.headers:
                            raise ValueError("Stateful MCP sessions are unsupported")
                        if is_mcp and not notification:
                            content_type = response.headers.get("content-type", "").partition(";")[0]
                            if content_type.strip().lower() != "application/json":
                                raise ValueError("MCP requires a JSON response")
                        if text_response and response.headers.get("content-type", "").partition(";")[0].strip().lower() not in {"text/plain", "text/html"}:
                            raise ValueError("Unsupported documentation content type")
                        if response.headers.get("content-encoding", "identity").lower() != "identity":
                            raise ValueError("Compressed response unsupported")
                        data = bytearray()
                        async for chunk in response.aiter_raw(chunk_size=4096):
                            if guardian.status()["stopped"] or guardian.epoch != epoch:
                                raise PermissionError("Revoked")
                            data.extend(chunk)
                            if len(data)>65536:
                                raise ValueError("Response too large")
                        if guardian.status()["stopped"] or guardian.epoch != epoch:
                            raise PermissionError("Revoked")
                        if notification:
                            if response.status_code != 202 or data:
                                raise ValueError("Invalid MCP notification response")
                            return None
                        return bytes(data) if text_response else json.loads(data)

        task = asyncio.create_task(exchange())
        try:
            while True:
                if guardian.status()["stopped"] or guardian.epoch != epoch:
                    raise PermissionError("Revoked")
                done, _ = await asyncio.wait({task}, timeout=0.1)
                if done:
                    if guardian.status()["stopped"] or guardian.epoch != epoch:
                        raise PermissionError("Revoked")
                    return task.result()
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
