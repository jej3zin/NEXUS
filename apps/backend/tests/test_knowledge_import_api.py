from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from nexus import knowledge_import_api as api, knowledge_ingest, knowledge_stage
from test_knowledge_stage import Store, Guardian, counts


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    app.include_router(api.router)
    app.state.learning = Store(tmp_path / "state.sqlite")
    app.state.core = SimpleNamespace(guardian=Guardian())
    with TestClient(app) as http:
        yield http, app.state.learning, app.state.core.guardian


PREFIX = "/api/v1/learning/knowledge/imports"
DATA = b'{"id":1}\n{"id":2}'
HEADERS = {"Content-Type": "application/octet-stream"}


def preview(http, data=DATA):
    return http.post(PREFIX + "/preview", params={"kind": "jsonl"}, content=data, headers=HEADERS)


def stage(http, digest, data=DATA):
    return http.post(PREFIX + "/stage", params={"kind": "jsonl", "digest": digest, "confirmed": "true"},
                     content=data, headers=HEADERS)


def staged(http):
    pre = preview(http)
    assert pre.status_code == 200
    response = stage(http, pre.json()["digest"])
    assert response.status_code == 201
    return response.json()


def review(http, source):
    response = http.get(PREFIX + "/review", params={"source": source})
    assert response.status_code == 200
    return response.json()


def approve(http, batch, **overrides):
    body = dict(source=batch["source"], digest=batch["digest"], note="Reviewed by operator", confirmed=True)
    body.update(overrides)
    return http.post(PREFIX + "/review", json=body)


def test_preview_stage_review_roundtrip(client):
    http, store, guardian = client
    first = preview(http).json()
    assert first["count"] == 2 and len(first["records"]) == 2
    assert counts(store) == (0, 0)
    receipt = staged(http)
    assert counts(store) == (2, 0)
    assert stage(http, first["digest"]).json()["skipped"] == 2
    batch = review(http, receipt["source"])
    assert approve(http, batch, confirmed=False).status_code == 403
    assert approve(http, batch, confirmed="true").status_code == 422
    assert counts(store) == (2, 0)
    result = approve(http, batch)
    assert result.status_code == 200 and result.json()["approved"] == 2
    assert counts(store) == (2, 2)
    assert approve(http, batch).status_code == 422
    assert review(http, receipt["source"])["count"] == 0


def test_body_limits_and_type(client, monkeypatch):
    http, _, _ = client
    monkeypatch.setattr(knowledge_ingest, "MAX_BYTES", 8)
    assert preview(http).status_code == 413
    resp = http.post(PREFIX + "/preview", params={"kind": "txt"}, content=iter([b"12345", b"67890"]), headers=HEADERS)
    assert resp.status_code == 413
    assert http.post(PREFIX + "/preview", params={"kind": "txt"}, content=b"ok").status_code == 415
    assert http.post(PREFIX + "/preview", params={"kind": "txt"}, content=b"ok", headers={**HEADERS, "Content-Encoding": "gzip"}).status_code == 415


def test_stale_file_and_stale_review(client):
    http, store, _ = client
    pre = preview(http).json()
    assert stage(http, pre["digest"], b'{"id":3}').status_code == 422
    receipt = staged(http)
    batch = review(http, receipt["source"])
    with store.connect() as db:
        db.execute("UPDATE learning_proposals SET state='rejected' WHERE id=?", (batch["records"][0]["id"],))
    assert approve(http, batch).status_code == 422
    assert counts(store) == (2, 0)
    assert approve(http, review(http, receipt["source"])).json()["approved"] == 1


def test_denied_and_revoked(client, monkeypatch):
    http, store, guardian = client
    guardian.denied.add("learning.read")
    assert preview(http).status_code == 403
    guardian.denied.clear()
    pre = preview(http).json()
    original = api.bounded_body
    async def revoke(*args, **kwargs):
        result = await original(*args, **kwargs)
        guardian.epoch += 1
        return result
    monkeypatch.setattr(api, "bounded_body", revoke)
    assert stage(http, pre["digest"]).status_code == 403
    assert counts(store) == (0, 0)


def test_approval_failure_rolls_back(client):
    http, store, guardian = client
    receipt = staged(http)
    batch = review(http, receipt["source"])
    guardian.denied.add("memory.write")
    assert approve(http, batch).status_code == 403
    guardian.denied.clear()
    with store.connect() as db:
        db.execute("CREATE TRIGGER fail BEFORE INSERT ON memories WHEN NEW.content = '{\"id\":2}' BEGIN SELECT RAISE(ABORT, 'test'); END")
    assert approve(http, batch).status_code == 503
    assert counts(store) == (2, 0)
    assert review(http, receipt["source"])["digest"] == batch["digest"]


def test_stage_requires_explicit_confirmation(client):
    http, store, _ = client
    digest = preview(http).json()["digest"]
    assert http.post(PREFIX + "/stage", params={"kind": "jsonl", "digest": digest}, content=DATA, headers=HEADERS).status_code == 422
    assert counts(store) == (0, 0)
