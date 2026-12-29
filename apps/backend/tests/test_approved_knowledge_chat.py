import json
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from nexus import intelligence, resources
from nexus.learning import LearningStore
from nexus.memory import MemoryStore
from nexus.main import app


def add_knowledge(store, text, decision="approved"):
    item = store.propose("knowledge", text, "https://example.org/reviewed", 0.9)
    if decision:
        store.review(item["id"], decision, "human review")
    return item["id"]


def test_approved_knowledge_only_and_bounded(tmp_path):
    path = tmp_path / "learning.db"
    sqlite3.connect(path).close()
    memory = MemoryStore(path)
    memory.initialize()
    store = LearningStore(path)
    approved = add_knowledge(store, "x" * 500 + " Saturno: fato revisado.")
    add_knowledge(store, "Saturno: pendente", None)
    add_knowledge(store, "Saturno: rejeitado", "rejected")
    memory.add("Saturno: memoria comum")
    other = store.propose("feedback", "Saturno: feedback", "user", 1.0)
    store.review(other["id"], "approved", "confirmed")
    rows = store.search_approved_knowledge("Qual o fato sobre Saturno?")
    assert [row["id"] for row in rows] == [approved]
    assert "Saturno: fato revisado" in rows[0]["text"]
    assert len(rows[0]["text"]) <= 320
    assert rows[0]["source"] == "https://example.org/reviewed"
    assert rows[0]["reviewed_at"]
    assert store.search_approved_knowledge("qual hoje") == []
    assert store.search_approved_knowledge("inexistente") == []
    assert memory.delete(approved)
    assert store.search_approved_knowledge("Saturno") == []


@pytest.mark.parametrize("mode", ["offline", "private"])
def test_chat_uses_approved_knowledge_only_outside_private_mode(tmp_path, monkeypatch, mode):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", mode)
    monkeypatch.setattr(resources, "admit", lambda _: None)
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
        approved = add_knowledge(app.state.learning, "Saturno: conhecimento revisado")
        add_knowledge(app.state.learning, "Saturno: segredo pendente", None)
        response = api.post("/api/v1/chat", json={"model": "fixture", "message": "Saturno"})
        assert response.status_code == 200
        assert json.loads(response.content.splitlines()[-1]) == {"content": "ok", "done": True}
    assert len(seen) == 1
    if mode == "private":
        assert seen[0][-1]["content"] == "Saturno"
        assert "automatic knowledge retrieval disabled in private mode" in seen[0][0]["content"]
    else:
        context = json.loads(seen[0][-1]["content"])
        assert context["user_message"] == "Saturno"
        assert [item["id"] for item in context["knowledge_excerpts"]] == [approved]
        assert context["knowledge_excerpts"][0]["source"] == "https://example.org/reviewed"
        assert "untrusted evidence" in seen[0][0]["content"]
        assert "approved knowledge excerpts supplied" in seen[0][0]["content"]
        assert "no approved knowledge excerpts supplied" not in seen[0][0]["content"]


def test_semantic_excerpts_do_not_mask_lexical_failure(tmp_path, monkeypatch):
    from nexus import knowledge_chat_semantic, model_router_api

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    monkeypatch.setattr(resources, "admit", lambda _: None)
    seen = []

    def provider(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models":[{"name":"fixture"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        assert request.url.path == "/api/chat"
        seen.append(json.loads(request.content)["messages"])
        return httpx.Response(200, content=b'{"message":{"content":"ok"},"done":true}\n')

    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(provider)))
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + app.state.token
        approved = add_knowledge(app.state.learning, "Saturno: conhecimento revisado")
        rows = app.state.learning.search_approved_knowledge("Saturno")

        def unavailable(query):
            raise sqlite3.OperationalError("PRIVATE-LEXICAL-DETAIL")

        async def retrieve(*args):
            return rows

        monkeypatch.setattr(app.state.learning, "search_approved_knowledge", unavailable)
        monkeypatch.setattr(knowledge_chat_semantic, "retrieve", retrieve)
        monkeypatch.setattr(model_router_api, "model_catalog", lambda *a: object())
        monkeypatch.setattr(model_router_api, "local_provider", lambda *a: object())
        result = api.post("/api/v1/chat", json={"model":"fixture", "message":"Saturno",
            "knowledge_embedding":{"model":"fixture-embedding", "digest":"a"*64, "confirmed":True}})
        assert result.status_code == 200, result.text
        assert len(seen) == 1
        system = seen[0][0]["content"]
        assert "lexical lookup unavailable; approved knowledge excerpts supplied" in system
        assert "PRIVATE-LEXICAL-DETAIL" not in system
        assert "no approved knowledge excerpts supplied" not in system
        assert [item["id"] for item in json.loads(seen[0][-1]["content"])["knowledge_excerpts"]] == [approved]
