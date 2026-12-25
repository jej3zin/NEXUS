"""Real import/review HTTP routes, transactions and Guardian; isolated app fixture."""
from contextlib import closing
from hashlib import sha256
import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nexus import knowledge_import_api as api
from nexus.guardian import Policy, RuntimeGuardian
from nexus.knowledge_upload import Uploads
from nexus.schema import initialize_schema

PREFIX = "/api/v1/learning/knowledge/imports"
DATA = b'{"text":"primeiro registro"}\n{"text":"segundo registro"}'
HEADERS = {"Content-Type": "application/octet-stream"}
ACTIONS = frozenset({"learning.read", "learning.write", "learning.review", "memory.write",
                     "guardian.stop", "guardian.resume"})


@pytest.fixture(params=[False, True], ids=["standalone", "shared"])
def services(tmp_path, request):
    tmp_path.chmod(0o700)
    path = tmp_path / "state.db"
    initialize_schema(path)
    policy = Policy(allowed=ACTIONS)
    guardian = RuntimeGuardian(path, policy, shared_control=request.param)
    controller = RuntimeGuardian(path, policy, shared_control=True) if request.param else guardian
    uploads = Uploads(guardian, directory=tmp_path)
    # Import services depend only on the store connection contract; use the
    # real schema and SQLite connections without unrelated runtime services.
    def connect():
        db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)
        db.row_factory = sqlite3.Row
        return db
    app = FastAPI()
    app.include_router(api.router)
    app.state.learning = SimpleNamespace(connect=connect)
    app.state.core = SimpleNamespace(guardian=guardian)
    app.state.knowledge_uploads = uploads
    try:
        with TestClient(app) as client:
            yield client, guardian, controller, connect, uploads
    finally:
        uploads.close()


def counts(connect):
    with closing(connect()) as db:
        return tuple(db.execute("SELECT count(*) FROM " + table).fetchone()[0]
                     for table in ("learning_proposals", "memories"))


def begin(client):
    result = client.post(PREFIX + "/uploads", params={"kind": "jsonl", "size": len(DATA),
                         "file_digest": sha256(DATA).hexdigest()})
    assert result.status_code == 201
    return PREFIX + "/uploads/" + result.json()["upload_id"]


def stage(client):
    url = begin(client)
    result = client.put(url + "/chunk", params={"offset": 0}, content=DATA, headers=HEADERS)
    assert result.status_code == 200 and result.json()["complete"]
    result = client.post(url + "/preview")
    assert result.status_code == 200 and result.json()["count"] == 2
    params = {"digest": result.json()["digest"], "confirmed": "true"}
    result = client.post(url + "/stage", params=params)
    assert result.status_code == 201 and result.json()["created"] == 2
    source = result.json()["source"]
    assert client.post(url + "/stage", params=params).json()["skipped"] == 2
    assert client.delete(url).json() == {"discarded": True}
    review = client.get(PREFIX + "/review", params={"source": source})
    assert review.status_code == 200 and review.json()["count"] == 2
    return {"source": source, "digest": review.json()["digest"], "note": "Revisado", "confirmed": True}


def test_review_is_explicit_and_atomic(services):
    client, _, _, connect, _ = services
    body = stage(client)
    assert counts(connect) == (2, 0)
    assert client.post(PREFIX + "/review", json={**body, "confirmed": False}).status_code == 403
    assert client.post(PREFIX + "/review", json={**body, "digest": "0"*64}).status_code == 422
    assert counts(connect) == (2, 0)
    result = client.post(PREFIX + "/review", json=body)
    assert result.status_code == 200 and result.json()["approved"] == 2
    assert counts(connect) == (2, 2)
    assert client.post(PREFIX + "/review", json=body).status_code == 422
    with closing(connect()) as db:
        assert db.execute("SELECT count(*) FROM learning_proposals p JOIN memories m ON m.id=p.id "
                          "AND m.content=p.content AND m.source='learning:'||p.id WHERE p.state='approved'").fetchone()[0] == 2
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_review_revoked_during_http_body_read(services, monkeypatch):
    client, guardian, controller, connect, _ = services
    body = stage(client)
    original = api.bounded_body
    epoch = guardian.epoch

    async def revoke(*args, **kwargs):
        data = await original(*args, **kwargs)
        controller.set_stopped(True)
        controller.set_stopped(False)
        return data

    with monkeypatch.context() as patch:
        patch.setattr(api, "bounded_body", revoke)
        assert client.post(PREFIX + "/review", json=body).status_code == 403
    assert guardian.epoch != epoch
    assert counts(connect) == (2, 0)
    assert client.post(PREFIX + "/review", json=body).status_code == 200
    assert counts(connect) == (2, 2)
