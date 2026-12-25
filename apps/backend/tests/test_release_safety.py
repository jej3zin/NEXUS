import json

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from nexus import intelligence, resources
from nexus.main import app
from nexus.self_maintenance_api import (
    ApplyRequest,
    apply_cleanup_route,
)


@pytest.mark.parametrize("confirmed", [True, False])
def test_cleanup_disabled(confirmed):
    with pytest.raises(HTTPException) as exc:
        apply_cleanup_route(
            None,
            ApplyRequest(
                revision="a" * 64,
                confirmed=confirmed,
            ),
        )
    assert exc.value.status_code == 503


@pytest.mark.parametrize(
    "capabilities, frames, expected_reason",
    [
        (
            ["completion", "thinking"],
            [{"message": {"content": "Resposta"}, "done": True}],
            None,
        ),
        (
            ["completion"],
            [{"message": {"content": "Resposta"}, "done": True}],
            None,
        ),
        (
            ["completion", "thinking"],
            [{"message": {"thinking": "Internal"}, "done": True}],
            "empty_response",
        ),
        (
            ["completion"],
            [{"message": {"content": "   "}, "done": True}],
            "empty_response",
        ),
        (
            ["completion"],
            [{
                "message": {"content": "Parcial"},
                "done": True,
                "done_reason": "length",
            }],
            "output_truncated",
        ),
        (
            ["completion", "thinking"],
            [{"done": True, "done_reason": "length"}],
            "output_truncated",
        ),
        (
            ["completion"],
            [
                {"message": {"content": "Resposta"}, "done": False},
                {"done": True},
            ],
            None,
        ),
    ],
)
def test_generation_safety(
    tmp_path, monkeypatch, capabilities, frames, expected_reason
):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(resources, "admit", lambda _: None)
    calls = []

    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "local"}]}
            )
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"capabilities": capabilities}
            )

        assert request.url.path == "/api/chat"
        calls.append(json.loads(request.content))

        return httpx.Response(
            200,
            text="".join(json.dumps(f) + "\n" for f in frames),
        )

    monkeypatch.setattr(
        intelligence,
        "client",
        lambda: httpx.AsyncClient(
            base_url=intelligence.OLLAMA,
            transport=httpx.MockTransport(handler),
        ),
    )

    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.headers["Authorization"] = "Bearer " + app.state.token

        response = c.post(
            "/api/v1/chat",
            json={"model": "local", "message": "hello"},
        )

        assert response.status_code == 200
        assert len(calls) == 1

        if "thinking" in capabilities:
            assert calls[0]["think"] is False
        else:
            assert "think" not in calls[0]

        chunks = [
            json.loads(line)
            for line in response.text.splitlines()
        ]

        assert chunks[-1]["done"] is True

        if expected_reason:
            assert chunks[-1]["reason"] == expected_reason
            assert "error" in chunks[-1]
        else:
            assert not any("error" in c for c in chunks)
            assert "".join(
                c.get("content", "") for c in chunks
            ) == "Resposta"

        if expected_reason == "output_truncated":
            assert all(not c["done"] for c in chunks[:-1])

        assert "Internal" not in response.text
        assert not intelligence.generation.locked()



def test_context_overflow_blocks_generation(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(resources, "admit", lambda _: None)
    monkeypatch.setattr(intelligence, "NEXUS_IDENTITY", "x" * 20000)
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "local"}]}
            )
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        pytest.fail("Generation must not start")

    monkeypatch.setattr(
        intelligence,
        "client",
        lambda: httpx.AsyncClient(
            base_url=intelligence.OLLAMA,
            transport=httpx.MockTransport(handler),
        ),
    )

    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.headers["Authorization"] = "Bearer " + app.state.token
        response = c.post(
            "/api/v1/chat",
            json={"model": "local", "message": "hello"},
        )
        assert response.status_code == 422
        assert "context budget" in response.json()["detail"]
        assert "/api/chat" not in calls
        assert not intelligence.generation.locked()
