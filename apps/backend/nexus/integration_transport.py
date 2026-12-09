"""Explicitly configured HTTPS read-only transport; never accepts URLs from tool arguments."""
import asyncio
import json
import os
import httpx
from urllib.parse import urlsplit, urlencode

WIKI_LANGUAGES = frozenset({"pt", "en", "es", "fr", "de", "ja"})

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
        self.public_search = False
        self.search_headers = {}

    @classmethod
    def wikipedia_search(cls, language, query):
        # A scoped query-string exception is generated internally from a fixed
        # host and path. User input is a search term, never a URL or parameter name.
        if language not in WIKI_LANGUAGES or not isinstance(query, str):
            raise ValueError("Invalid search language or query")
        query = query.strip()
        if not 1 <= len(query) <= 160 or len(query.encode("utf-8")) > 400 or any(ord(c) < 32 or ord(c) == 127 for c in query):
            raise ValueError("Invalid search query")
        transport = cls(f"https://{language}.wikipedia.org/w/rest.php/v1/search/page")
        transport.endpoint += "?" + urlencode({"q": query, "limit": 5})
        transport.public_search = True
        return transport


    @classmethod
    def source_search(cls, provider, language, query):
        if provider == "wikipedia":
            return cls.wikipedia_search(language, query)
        # Reuse the exact same validation as Wikipedia, without a network call.
        cls.wikipedia_search(language, query)
        query = query.strip()
        headers = {}
        if provider == "github":
            endpoint = "https://api.github.com/search/repositories"
            params = {"q": query, "per_page": 5}
            headers["Accept"] = "application/vnd.github+json"
        elif provider == "x":
            endpoint = "https://api.x.com/2/tweets/search/recent"
            params = {"query": query, "max_results": 10, "tweet.fields": "created_at,lang,author_id"}
            secret = os.environ.get("NEXUS_X_BEARER_TOKEN", "")
            if not secret or len(secret) > 2048 or any(not 33 <= ord(c) <= 126 for c in secret):
                raise PermissionError("X credential unavailable")
            headers["Authorization"] = "Bearer " + secret
        elif provider == "youtube":
            endpoint = "https://www.googleapis.com/youtube/v3/search"
            params = {"part": "snippet", "type": "video", "q": query,
                      "maxResults": 5, "relevanceLanguage": language}
            secret = os.environ.get("NEXUS_YOUTUBE_API_KEY", "")
            if not secret or len(secret) > 256 or any(not 33 <= ord(c) <= 126 for c in secret):
                raise PermissionError("YouTube credential unavailable")
            headers["x-goog-api-key"] = secret
        else:
            raise ValueError("Unknown research provider")
        transport = cls(endpoint)
        transport.endpoint += "?" + urlencode(params)
        transport.public_search = True
        transport.search_headers = headers
        return transport

    async def request(self, guardian, approval, payload=None, *, mcp_version=None, text_response=False, consumer="controller"):
        if self.public_search and (payload is not None or mcp_version is not None or text_response or self.token):
            raise ValueError("Public search requires JSON GET without caller credentials")
        with guardian.lock:
            guardian.require("network.external", scope=self.endpoint, approval=approval, consumer=consumer)
            epoch = guardian.epoch
        if text_response and (payload is not None or mcp_version is not None or self.token):
            raise ValueError("Text transport requires anonymous GET")
        headers = {"Accept": "text/plain, text/html" if text_response else "application/json", "Accept-Encoding": "identity"}
        if self.public_search:
            headers["User-Agent"] = "NEXUS/1.0 (https://github.com/jej3zin/NEXUS)"
            headers.update(self.search_headers)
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
                        if self.public_search and response.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
                            raise ValueError("Public search requires JSON")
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
