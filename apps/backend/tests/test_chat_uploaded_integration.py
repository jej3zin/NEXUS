"""Full Foundation lifespan, native bearer boundary and controlled Ollama transport."""
from base64 import b64encode
from hashlib import sha256
import json
import sqlite3
from struct import pack
from uuid import uuid4
from zlib import compress, crc32

import httpx
import pytest
from fastapi.testclient import TestClient
from nexus import intelligence, resources
from nexus.main import app

UPLOAD = "/api/v1/chat/uploads"
CHAT = "/api/v1/chat"


@pytest.fixture
def session(tmp_path, monkeypatch, request):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", getattr(request, "param", "offline"))
    monkeypatch.setattr(resources, "admit", lambda _: None)
    monkeypatch.setattr(resources, "snapshot", lambda _: {
        "ram": {"total": 4*1024**3, "available": 3*1024**3},
        "effective_ram": {"total": 4*1024**3, "available": 3*1024**3}})
    calls = []

    def provider(request):
        assert request.url.host == "127.0.0.1"
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "fixture"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"capabilities": ["vision"]})
        assert request.url.path == "/api/chat"
        calls.append(json.loads(request.content))
        return httpx.Response(200, content=b'{"message":{"content":"ok"},"done":true}\n')

    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url=intelligence.OLLAMA, transport=httpx.MockTransport(provider)))
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + app.state.token
        yield api, calls
        assert not intelligence.active_generations
        assert not intelligence.generation.locked()


def png():
    def chunk(name, data):
        return pack(">I", len(data)) + name + data + pack(">I", crc32(name + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", compress(b"\x00\x00\x00\x00")) + chunk(b"IEND", b""))


def upload(api, files):
    key = str(uuid4())
    url = UPLOAD + "/" + key
    specs = [{"kind": kind, "size": len(data), "digest": sha256(data).hexdigest()} for kind, data in files]
    assert api.post(url, json={"files": specs}).status_code == 201
    for index, (_, data) in enumerate(files):
        r = api.put(f"{url}/files/{index}/chunk?offset=0", content=data,
                    headers={"Content-Type": "application/octet-stream"})
        assert r.status_code == 200
    assert r.json()["complete"] is True
    return key, url


def payload(key):
    return {"model": "fixture", "message": "Saturno", "request_id": key, "uploaded_attachments": True}


def approved(text, decision="approved"):
    item = app.state.learning.propose("knowledge", text, "https://example.org/reviewed", 0.9)
    if decision:
        app.state.learning.review(item["id"], decision, "human review")
    return item["id"]


def assert_ok(response):
    assert response.status_code == 200
    assert json.loads(response.content.splitlines()[-1]) == {"content": "ok", "done": True}


def test_uploaded_document_image_and_approved_context(session):
    api, calls = session
    ident = approved("Saturno: referência revisada")
    approved("Saturno: segredo pendente", None)
    approved("Saturno: segredo rejeitado", "rejected")
    app.state.memory.add("Saturno: memória não solicitada")
    before = app.state.memory.export()
    document, image = b"Documento local", png()
    key, url = upload(api, [("txt", document), ("png", image)])
    assert_ok(api.post(CHAT, json=payload(key)))
    current = calls[-1]["messages"][-1]
    outer = json.loads(current["content"])
    inner = json.loads(outer["question_and_context"])
    assert outer["document_excerpt"] == document.decode()
    assert current["images"] == [b64encode(image).decode()]
    assert inner["user_message"] == "Saturno"
    assert [row["id"] for row in inner["knowledge_excerpts"]] == [ident]
    assert "memory_excerpts" not in inner
    assert "question_and_context" in calls[-1]["messages"][0]["content"]
    assert api.get(url).status_code == 422
    assert api.post(CHAT, json=payload(key)).status_code == 422
    assert len(calls) == 1 and app.state.memory.export() == before
    assert_ok(api.post(CHAT, json={"model": "fixture", "message": "Saturno"}))
    assert "images" not in calls[-1]["messages"][-1]
    assert "document_excerpt" not in json.loads(calls[-1]["messages"][-1]["content"])


def test_conflicting_inputs_and_cloud_do_not_consume(session):
    api, calls = session
    key, url = upload(api, [("txt", b"local")])
    for body, code in [({**payload(key), "attachments": [{"kind": "txt", "data": "YQ=="}]}, 422),
                       ({**payload(key), "request_id": None}, 422),
                       ({**payload(key), "model": "fixture:cloud"}, 415)]:
        assert api.post(CHAT, json=body).status_code == code
        assert api.get(url).json()["complete"] is True
    assert not calls
    assert_ok(api.post(CHAT, json=payload(key)))


def test_resource_failure_preserves_retryable_bundle(session, monkeypatch):
    api, calls = session
    key, url = upload(api, [("txt", b"local")])
    def fail(_):
        raise RuntimeError("Insufficient local resources")
    with monkeypatch.context() as patch:
        patch.setattr(resources, "admit", fail)
        assert api.post(CHAT, json=payload(key)).status_code == 503
    assert not calls and api.get(url).json()["complete"] is True
    assert_ok(api.post(CHAT, json=payload(key)))


def test_stop_resume_during_worker_preflight_blocks_generation(session, monkeypatch):
    api, calls = session
    key, url = upload(api, [("txt", b"local")])
    guardian = app.state.core.guardian
    def revoke(_):
        guardian.set_stopped(True)
        guardian.set_stopped(False)
    with monkeypatch.context() as patch:
        patch.setattr(resources, "admit", revoke)
        assert api.post(CHAT, json=payload(key)).status_code == 403
    assert not calls
    assert api.get(url).status_code == 422
    assert api.delete(url).json() == {"discarded": True}


@pytest.mark.parametrize("failure", [ValueError, RecursionError, sqlite3.OperationalError])
def test_optional_knowledge_error_preserves_chat(session, monkeypatch, failure):
    api, calls = session
    def fail(query):
        raise failure("private database detail")
    monkeypatch.setattr(app.state.learning, "search_approved_knowledge", fail)
    assert_ok(api.post(CHAT, json={"model": "fixture", "message": "Saturno"}))
    messages = calls[-1]["messages"]
    assert messages[-1]["content"] == "Saturno"
    assert "Approved local knowledge could not be retrieved" in messages[0]["content"]
    assert "private database detail" not in messages[0]["content"]


def test_stale_embedding_preference_falls_back(session):
    api, calls = session
    assert_ok(api.post(CHAT, json={"model": "fixture", "message": "Saturno",
                                  "saved_knowledge_embedding": {"revision": 1, "confirmed": True}}))
    assert "Saved embedding preference unavailable or changed" in calls[-1]["messages"][0]["content"]


@pytest.mark.parametrize("session", ["private"], indirect=True)
def test_private_mode_and_native_boundary(session):
    api, calls = session
    approved("Saturno: referência revisada")
    assert api.get(UPLOAD + "/capabilities", headers={"Authorization": ""}).status_code == 401
    assert api.get(UPLOAD + "/capabilities", headers={"Origin": "https://example.org"}).status_code == 403
    assert api.get(UPLOAD + "/capabilities").json()["available"] is False
    key = str(uuid4())
    spec = {"kind": "txt", "size": 1, "digest": sha256(b"a").hexdigest()}
    assert api.post(UPLOAD + "/" + key, json={"files": [spec]}).status_code == 403
    assert api.post(CHAT, json=payload(key)).status_code == 403
    assert not calls
    assert_ok(api.post(CHAT, json={"model": "fixture", "message": "Saturno",
                                  "attachment": {"kind": "txt", "data": "YQ=="}}))
    assert json.loads(calls[-1]["messages"][-1]["content"]) == {
        "question_and_context": "Saturno", "document_excerpt": "a"}
