"""Explicitly configured HTTPS read-only transport; never accepts URLs from tool arguments."""
import asyncio
import json
import httpx
from urllib.parse import urlsplit

class ExternalTransport:
    def __init__(self, endpoint: str, token: str | None = None):
        url = urlsplit(endpoint)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.fragment or url.query:
            raise ValueError("HTTPS endpoint required")
        self.endpoint = endpoint
        self.token = token

    async def request(self, guardian, approval, payload=None):
        with guardian.lock:
            guardian.require("network.external", scope=self.endpoint, approval=approval)
            epoch = guardian.epoch
        headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        async def exchange():
            async with asyncio.timeout(10):
                async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=5) as client:
                    async with client.stream("GET" if payload is None else "POST", self.endpoint, headers=headers, json=payload) as response:
                        response.raise_for_status()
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
                        return json.loads(data)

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
