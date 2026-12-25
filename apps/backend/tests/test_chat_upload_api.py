from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from nexus.chat_upload import ChatUploads, CHUNK_BYTES
from nexus.chat_upload_api import router
from test_chat_upload import Guardian, spec


@pytest.fixture
def api(tmp_path):
    g=Guardian(); uploads=ChatUploads(g,directory=tmp_path)
    app=FastAPI();app.include_router(router);app.state.chat_uploads=uploads
    with TestClient(app) as client:
        yield client,uploads,g
    uploads.close()


def test_http_roundtrip(api):
    client,uploads,_=api;key=str(uuid4());url="/api/v1/chat/uploads/"+key
    assert client.post(url,json={"files":[spec("txt",b"abcdef")]}).status_code==201
    headers={"Content-Type":"application/octet-stream"}
    assert client.put(url+"/files/0/chunk?offset=0",content=b"abc",headers=headers).status_code==200
    assert client.get(url).json()["files"][0]["received"]==3
    assert client.put(url+"/files/0/chunk?offset=3",content=b"def",headers=headers).json()["complete"]
    assert uploads.consume(key)[1]==[("txt",b"abcdef")]
    assert client.get(url).status_code==422
    assert client.delete(url).json()=={"discarded":True}


def test_http_limits_and_permissions(api):
    client,_,g=api;url="/api/v1/chat/uploads/"+str(uuid4());files={"files":[spec("png",b"abc")]}
    g.denied.add("vision.analyze");assert client.post(url,json=files).status_code==403;g.denied.clear()
    assert client.post(url,content=b"x"*4097,headers={"Content-Type":"application/json"}).status_code==413
    assert client.post(url,json=files).status_code==201
    assert client.put(url+"/files/0/chunk?offset=0",content=b"abc").status_code==415
    assert client.put(url+"/files/0/chunk?offset=0",content=b"x"*(CHUNK_BYTES+1),headers={"Content-Type":"application/octet-stream"}).status_code==413
    assert client.put(url+"/files/4/chunk?offset=0",content=b"abc",headers={"Content-Type":"application/octet-stream"}).status_code==422
    assert client.get(url).json()["files"][0]["received"]==0
    assert client.delete(url).status_code==200



def test_capabilities_and_private_mode(api):
    client,uploads,g=api;url="/api/v1/chat/uploads/capabilities"
    assert client.get(url).json()=={"available":True,"session_only":True}
    g.denied.add("chat.generate")
    assert client.get(url).json()["available"] is True
    g.denied.clear();uploads.enabled=False
    assert client.get(url).json()=={"available":False,"session_only":True}
    assert client.post("/api/v1/chat/uploads/"+str(uuid4()),json={"files":[spec("txt",b"abc")]}).status_code==403
    uploads.close()
    assert client.get(url).json()["available"] is False



def test_sqlite_failure_is_service_unavailable(api, monkeypatch):
    import sqlite3
    client, uploads, guardian = api
    key = str(uuid4())
    url = "/api/v1/chat/uploads/" + key
    def unavailable(*args):
        raise sqlite3.OperationalError("private database detail")
    monkeypatch.setattr(guardian, "require", unavailable)
    response = client.post(url, json={"files": [spec("txt", b"abc")]})
    assert response.status_code == 503
    assert response.json() == {"detail": "Chat upload unavailable"}
    assert not uploads.bundles
