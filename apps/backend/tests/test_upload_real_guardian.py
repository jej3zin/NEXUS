"""Real SQLite/Guardian integration, with isolated HTTP application and no inference."""
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nexus.schema import initialize_schema
from nexus.guardian import Policy, RuntimeGuardian
from nexus.chat_upload import ChatUploads
from nexus.chat_upload_api import router
from nexus.chat_upload_handoff import take, RawAttachment
from nexus.knowledge_upload import Uploads

ACTIONS = frozenset({"chat.generate", "documents.read", "vision.analyze", "learning.read",
                     "guardian.stop", "guardian.resume"})


@pytest.fixture(params=[False, True], ids=["standalone", "shared"])
def services(tmp_path, request):
    tmp_path.chmod(0o700)
    db = tmp_path / "state.db"
    initialize_schema(db)
    policy = Policy(allowed=ACTIONS)
    guardian = RuntimeGuardian(db, policy, shared_control=request.param)
    controller = RuntimeGuardian(db, policy, shared_control=True) if request.param else guardian
    chat = ChatUploads(guardian, directory=tmp_path)
    knowledge = Uploads(guardian, directory=tmp_path)
    app = FastAPI()
    app.include_router(router)
    app.state.chat_uploads = chat
    try:
        with TestClient(app) as client:
            yield guardian, controller, chat, knowledge, client
    finally:
        chat.close()
        knowledge.close()


def begin_chat(client, data=b"documento local", kind="txt"):
    key = str(uuid4())
    url = "/api/v1/chat/uploads/" + key
    result = client.post(url, json={"files": [{"kind": kind, "size": len(data), "digest": sha256(data).hexdigest()}]})
    assert result.status_code == 201
    result = client.put(url + "/files/0/chunk?offset=0", content=data, headers={"Content-Type": "application/octet-stream"})
    assert result.status_code == 200 and result.json()["complete"]
    return key, url


def begin_knowledge(uploads, data=b"conhecimento local", paged=False):
    key = uploads.begin("txt", len(data), sha256(data).hexdigest(), paged=paged)["upload_id"]
    assert uploads.append(key, 0, data)["complete"]
    return key


def test_http_handoff_real_publication(services):
    guardian, _, uploads, _, client = services
    key, url = begin_chat(client)
    calls = []
    epoch, files, limit = take(uploads, key, lambda n,c: calls.append((n,c)), lambda: False)
    assert epoch == guardian.epoch
    assert files == [RawAttachment("txt", b"documento local")]
    assert limit == 2*1024*1024 and calls == [(20, 0)]
    assert client.get(url).status_code == 422
    assert client.delete(url).json() == {"discarded": True}
    audit = guardian.audit()
    assert any(r["action"] == "documents.read" and r["decision"] == "allow" for r in audit)


def test_stop_resume_during_handoff_never_reuses_bundle(services):
    guardian, controller, chat, knowledge, client = services
    key, url = begin_chat(client)
    k = begin_knowledge(knowledge)
    handles = [*chat.bundles[key].handles, knowledge.sessions[k].file]
    old_epoch = guardian.epoch

    def revoke(*_):
        controller.set_stopped(True)
        controller.set_stopped(False)

    with pytest.raises(PermissionError):
        take(chat, key, revoke, lambda: False)
    assert guardian.epoch != old_epoch
    chat.cleanup()
    knowledge.cleanup()
    assert all(h.closed for h in handles)
    assert client.get(url).status_code == 422
    assert not chat.bundles and not knowledge.sessions
    assert not guardian.status()["stopped"]
    fresh, _ = begin_chat(client)
    assert take(chat, fresh, lambda *_: None, lambda: False)[1] == [RawAttachment("txt", b"documento local")]


def test_permission_denial_and_stop_are_audited(services):
    guardian, controller, chat, knowledge, client = services
    guardian.policy = Policy(allowed=ACTIONS - {"documents.read"})
    key = str(uuid4())
    url = "/api/v1/chat/uploads/" + key
    data = b"secret"
    response = client.post(url, json={"files": [{"kind": "txt", "size": len(data), "digest": sha256(data).hexdigest()}]})
    assert response.status_code == 403 and not chat.bundles
    assert any(r["action"] == "documents.read" and r["decision"] == "deny" for r in guardian.audit())
    guardian.policy = Policy(allowed=ACTIONS)
    key, url = begin_chat(client)
    k = begin_knowledge(knowledge)
    controller.set_stopped(True)
    assert guardian.status()["stopped"]
    with pytest.raises(PermissionError):
        knowledge.begin("txt", len(data), sha256(data).hexdigest())
    assert client.delete(url).json() == {"discarded": True}
    assert knowledge.discard(k) == {"discarded": True}
    assert not chat.bundles and not knowledge.sessions
    assert any(r["action"] == "learning.read" and r["decision"] == "deny" for r in guardian.audit())
    controller.set_stopped(False)


def test_paged_read_revocation_and_descriptor_release(services):
    guardian, controller, _, knowledge, _ = services
    key = begin_knowledge(knowledge, paged=True)
    handle = knowledge.sessions[key].file
    with knowledge.complete_stream(key) as (kind, stream, size, digest, epoch):
        assert kind == "txt" and size == len(b"conhecimento local")
        assert digest == sha256(b"conhecimento local").hexdigest()
        assert stream.read(4) == b"conh"
        controller.set_stopped(True)
        knowledge.cleanup()
        assert handle.closed and knowledge.cancelled(key, epoch)
        with pytest.raises(PermissionError):
            with guardian.authorized_publication(epoch, ("learning.read",)):
                pytest.fail("stale publication")
        controller.set_stopped(False)
    assert not knowledge.processing
    assert not knowledge.sessions
