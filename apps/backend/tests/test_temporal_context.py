from datetime import datetime, timedelta, timezone
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from nexus import intelligence, resources
from nexus.main import app
from nexus.language_policy import USER_LANGUAGE, USER_LANGUAGE_GUIDANCE


def test_temporal_context_reads_clock_each_time(monkeypatch):
    zone = timezone(timedelta(hours=-3))
    values = iter([
        datetime(2026, 12, 31, 23, 59, 59, tzinfo=zone),
        datetime(2027, 1, 1, 0, 0, 0, tzinfo=zone),
    ])

    class Clock:
        @staticmethod
        def now():
            class Local:
                def astimezone(self):
                    return next(values)
            return Local()

    monkeypatch.setattr(intelligence, "datetime", Clock)
    assert "2026-12-31T23:59:59-03:00" in intelligence.temporal_context()
    after = intelligence.temporal_context()
    assert "2027-01-01T00:00:00-03:00" in after
    assert "does not update your factual knowledge" in after


@pytest.mark.parametrize("style", ["standard", "concise", "step_by_step"])
@pytest.mark.parametrize("question", ["Que dia é hoje?", "What day is it today?", "¿Qué día es hoy?"])
def test_chat_sends_current_time_before_history(tmp_path, monkeypatch, style, question):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(resources, "admit", lambda _: None)
    clock = "2026-12-09T10:44:00-03:00"
    monkeypatch.setattr(intelligence, "temporal_context", lambda: "Current local system date and time: " + clock)
    seen = []

    def provider(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "fixture"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        assert request.url.path == "/api/chat"
        seen.append(json.loads(request.content)["messages"])
        return httpx.Response(200, content=b'{"message":{"content":"ok"},"done":true}\n')

    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(provider)))
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + app.state.token
        response = api.post("/api/v1/chat", json={
            "model": "fixture", "message": question, "style": style,
            "history": [{"user": "Estamos em 2025?", "assistant": "Sim."}],
        })
        assert response.status_code == 200
        assert json.loads(response.content.splitlines()[-1]) == {"content": "ok", "done": True}
    assert len(seen) == 1
    assert seen[0][0]["role"] == "system"
    assert clock in seen[0][0]["content"]
    assert seen[0][1]["role"] == "user"
    assert seen[0][-1]["content"] == question
    assert USER_LANGUAGE == "pt-BR"
    assert USER_LANGUAGE_GUIDANCE in seen[0][0]["content"]
