"""Explicitly configured loopback llama.cpp and LocalAI adapters.

OpenAI-compatible /v1/models does not guarantee a weight digest. A private
operator manifest binds served IDs to reviewed artifact digests. This is an
operator attestation, not independent proof of what the server has loaded.
"""
import asyncio
import json
import math
import os
import stat

import httpx

from nexus.model_router import identity, integer

PROVIDERS = ("llamacpp", "localai")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def read_manifest(root, provider):
    if provider not in PROVIDERS:
        raise ValueError("Unknown provider")
    path = root / ("model-" + provider + "-identities.json")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        meta = os.fstat(handle.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077 or meta.st_nlink != 1:
            raise PermissionError("Unsafe provider manifest")
        raw = handle.read(65537)
    if len(raw) > 65536:
        raise ValueError("Manifest too large")
    data = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(data, dict) or set(data) != {"port", "models"}:
        raise ValueError("Invalid provider manifest")
    port = integer(data["port"], 1024, 65535)
    # Avoid accidentally treating Foundation or Ollama as an alternate provider.
    if port in (8765, 11434):
        raise ValueError("Reserved port")
    models = data["models"]
    if not isinstance(models, dict) or not 1 <= len(models) <= 100:
        raise ValueError("Invalid model manifest")
    normalized = {}
    for name, digest in models.items():
        identity(name, digest)
        normalized[name] = digest.removeprefix("sha256:")
    return port, normalized


class CompatibleProvider:
    def __init__(self, root, provider):
        self.root = root
        self.provider_id = provider
        self.config = read_manifest(root, provider)

    def _check_config(self):
        if read_manifest(self.root, self.provider_id) != self.config:
            raise ValueError("Provider manifest changed")

    async def _request(self, method, endpoint, payload=None):
        allowed = {("GET", "/v1/models"), ("POST", "/v1/chat/completions"), ("POST", "/v1/embeddings")}
        if (method, endpoint) not in allowed:
            raise ValueError("Unsupported provider endpoint")
        self._check_config()
        # Structured project previews can take longer on CPU-only providers.
        # Match the Ollama planner read budget; the planner still enforces its
        # 180-second overall deadline and polls Guardian while awaiting output.
        structured = (method == "POST" and endpoint == "/v1/chat/completions"
                      and isinstance(payload, dict)
                      and payload.get("response_format") == {"type": "json_object"})
        read_timeout = 150 if structured else 60
        async with httpx.AsyncClient(
            base_url="http://127.0.0.1:" + str(self.config[0]),
            trust_env=False, follow_redirects=False,
            timeout=httpx.Timeout(60, connect=3, read=read_timeout),
        ) as c:
            async with c.stream(method, endpoint, **({"json": payload} if payload is not None else {})) as response:
                response.raise_for_status()
                raw = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=4096):
                    raw.extend(chunk)
                    if len(raw) > 1048576:
                        raise ValueError("Provider response too large")
        self._check_config()
        value = json.loads(raw, object_pairs_hook=unique_object)
        if not isinstance(value, dict) or value.get("error"):
            raise ValueError("Invalid provider response")
        return value

    async def installed(self):
        async with asyncio.timeout(10):
            result = await self._request("GET", "/v1/models")
        rows = result.get("data")
        if not isinstance(rows, list) or len(rows) > 100:
            raise ValueError("Invalid provider catalog")
        seen = set()
        found = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str):
                raise ValueError("Invalid provider model")
            name = row["id"]
            if name in seen:
                raise ValueError("Ambiguous provider model")
            seen.add(name)
            digest = self.config[1].get(name)
            if digest is None:
                continue
            advertised = row.get("digest")
            if advertised is not None:
                identity(name, advertised)
                if advertised.removeprefix("sha256:") != digest:
                    continue
            found.append({"name": name, "digest": digest, "size_bytes": 0,
                          "quantization_reported": "unknown", "family_reported": "unknown",
                          "identity_source": "operator_manifest"})
        return found

    async def complete_messages(self, name, messages, output, tools=None, json_mode=False, *, observe_usage=None):
        if name not in self.config[1]:
            raise ValueError("Unknown reviewed model")
        if type(output) is not int or not 1 <= output <= (1800 if json_mode else 1024):
            raise ValueError("Invalid output budget")
        if not isinstance(messages, list) or not 1 <= len(messages) <= 32:
            raise ValueError("Invalid conversation")
        payload = {"model": name, "messages": messages, "stream": False, "max_tokens": output}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        value = await self._request("POST", "/v1/chat/completions", payload)
        if value.get("model") != name:
            raise ValueError("Provider returned a different model")
        choices = value.get("choices")
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            raise ValueError("Invalid completion")
        choice = choices[0]
        message = choice.get("message")
        if not isinstance(message, dict):
            raise ValueError("Invalid completion message")
        usage = value.get("usage")
        if observe_usage is not None and isinstance(usage, dict):
            observe_usage(usage.get("prompt_tokens"), usage.get("completion_tokens"))
        calls = message.get("tool_calls") or []
        if calls:
            if not tools or choice.get("finish_reason") != "tool_calls" or not isinstance(calls, list) or len(calls) != 1:
                raise ValueError("Unexpected tool request")
            call = calls[0]
            if not isinstance(call, dict) or call.get("type") != "function":
                raise ValueError("Invalid tool call")
            call_id = call.get("id")
            function = call.get("function")
            if not isinstance(call_id, str) or not 1 <= len(call_id) <= 200 or not isinstance(function, dict):
                raise ValueError("Invalid tool identity")
            tool_name = function.get("name")
            if tool_name not in {tool["function"]["name"] for tool in tools}:
                raise ValueError("Tool not offered")
            arguments = function.get("arguments")
            if not isinstance(arguments, str) or len(arguments) > 8000:
                raise ValueError("Invalid tool arguments")
            decoded = json.loads(arguments, object_pairs_hook=unique_object)
            if not isinstance(decoded, dict):
                raise ValueError("Invalid tool argument object")
            return {"content": "", "tool_calls": [{"id": call_id, "type": "function",
                     "function": {"name": tool_name, "arguments": decoded}}]}
        if choice.get("finish_reason") != "stop":
            raise ValueError("Incomplete completion")
        text = message.get("content")
        if not isinstance(text, str) or not text.strip() or len(text) > 65536:
            raise ValueError("Invalid completion text")
        return {"content": text}

    async def generate(self, name, prompt, context, output):
        message = await self.complete_messages(name, [{"role": "user", "content": prompt}], output)
        # OpenAI-compatible servers own context allocation; never invent an effective context.
        return {"text": message["content"], "effective_context": None}

    async def embed(self, name, text, context):
        if name not in self.config[1]:
            raise ValueError("Unknown reviewed model")
        value = await self._request("POST", "/v1/embeddings", {"model": name, "input": text})
        if value.get("model") != name:
            raise ValueError("Provider returned a different embedding model")
        rows = value.get("data")
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict) or rows[0].get("index") != 0:
            raise ValueError("Invalid embedding response")
        vector = rows[0].get("embedding")
        if not isinstance(vector, list) or not 1 <= len(vector) <= 16384:
            raise ValueError("Invalid embedding dimensions")
        if any(type(x) not in (int, float) or abs(x) > 1e10 or not math.isfinite(x) for x in vector):
            raise ValueError("Invalid embedding values")
        return vector
