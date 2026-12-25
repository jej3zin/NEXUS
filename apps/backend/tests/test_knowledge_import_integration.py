"""Run with the complete Foundation backend; no fake learning or Guardian services."""
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.learning import LearningStore
from nexus.memory import MemoryStore
from nexus.schema import initialize_schema
from nexus import knowledge_import_api as api


def test_real_knowledge_services(tmp_path, monkeypatch):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        "learning.read", "learning.write", "learning.review", "memory.write",
        "guardian.stop", "guardian.resume",
    })))
    store = LearningStore(path)
    app = FastAPI()
    app.include_router(api.router)
    app.state.learning = store
    app.state.core = SimpleNamespace(guardian=guardian)
    prefix = "/api/v1/learning/knowledge/imports"
    data = b'{"content":"Astronomia espacial","date":"2024"}'
    headers = {"Content-Type": "application/octet-stream"}
    with TestClient(app) as client:
        pre = client.post(prefix + "/preview", params={"kind": "jsonl"}, content=data, headers=headers)
        assert pre.status_code == 200
        params = {"kind": "jsonl", "digest": pre.json()["digest"], "confirmed": "true"}
        original = api.bounded_body
        async def revoke(*args, **kwargs):
            result = await original(*args, **kwargs)
            guardian.set_stopped(True)
            guardian.set_stopped(False)
            return result
        monkeypatch.setattr(api, "bounded_body", revoke)
        assert client.post(prefix + "/stage", params=params, content=data, headers=headers).status_code == 403
        assert store.list() == []
        monkeypatch.setattr(api, "bounded_body", original)
        staged = client.post(prefix + "/stage", params=params, content=data, headers=headers)
        assert staged.status_code == 201
        source = staged.json()["source"]
        assert MemoryStore(path).search("Astronomia") == []
        assert store.search_approved_knowledge("Astronomia") == []
        with pytest.raises(ValueError):
            store.propose("knowledge", "forged", source.upper(), 0.9)
        review = client.get(prefix + "/review", params={"source": source}).json()
        guardian.set_stopped(True)
        body = dict(source=source, digest=review["digest"], note="Reviewed", confirmed=True)
        assert client.post(prefix + "/review", json=body).status_code == 403
        guardian.set_stopped(False)
        approved = client.post(prefix + "/review", json=body)
        assert approved.status_code == 200
        assert approved.json()["approved"] == 1
    reopened = LearningStore(path)
    assert len(MemoryStore(path).search("Astronomia")) == 1
    assert len(reopened.search_approved_knowledge("Astronomia")) == 1
