from hashlib import sha256
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from nexus import knowledge_import_api as api, knowledge_upload
from test_knowledge_stage import Store, Guardian, counts

PREFIX = "/api/v1/learning/knowledge/imports"
DATA = b'{"id":1}\n{"id":2}'
HEADERS = {"Content-Type": "application/octet-stream"}


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    app.include_router(api.router)
    app.state.learning = Store(tmp_path / "state.sqlite")
    app.state.core = SimpleNamespace(guardian=Guardian())
    app.state.knowledge_uploads = knowledge_upload.Uploads(app.state.core.guardian)
    with TestClient(app) as http:
        yield http, app.state.learning, app.state.core.guardian
    app.state.knowledge_uploads.close()


def begin(http, data=DATA, digest=None):
    response = http.post(PREFIX+"/uploads", params={"kind":"jsonl","size":len(data),
                                                    "file_digest":digest or sha256(data).hexdigest()})
    assert response.status_code == 201
    return PREFIX+"/uploads/"+response.json()["upload_id"]


def chunk(http, url, offset, data):
    return http.put(url+"/chunk", params={"offset":offset}, content=data, headers=HEADERS)


def test_upload_stage_review_roundtrip(client):
    http, store, _ = client
    url = begin(http)
    assert chunk(http,url,0,DATA[:5]).json()["received"]==5
    assert http.get(url).json()["received"]==5
    assert chunk(http,url,0,DATA[:5]).json()["received"]==5
    assert chunk(http,url,5,DATA[5:]).json()["complete"]
    pre=http.post(url+"/preview")
    assert pre.status_code==200 and pre.json()["count"]==2
    assert counts(store)==(0,0)
    params={"digest":pre.json()["digest"],"confirmed":"true"}
    assert http.post(url+"/stage",params={"digest":params["digest"]}).status_code==422
    receipt=http.post(url+"/stage",params=params)
    assert receipt.status_code==201 and receipt.json()["created"]==2
    assert counts(store)==(2,0)
    assert http.post(url+"/stage",params=params).json()["skipped"]==2
    assert http.delete(url).json()["discarded"]
    assert http.get(url).status_code==422
    batch=http.get(PREFIX+"/review",params={"source":receipt.json()["source"]}).json()
    approved=http.post(PREFIX+"/review",json={"source":batch["source"],"digest":batch["digest"],
                      "note":"Reviewed","confirmed":True})
    assert approved.status_code==200 and counts(store)==(2,2)


def test_incomplete_bad_digest_and_revocation(client):
    http,store,g=client
    url=begin(http,digest="a"*64)
    assert http.post(url+"/preview").status_code==422
    assert chunk(http,url,0,DATA).status_code==200
    assert http.post(url+"/preview").status_code==422
    assert http.get(url).status_code==422
    url=begin(http)
    g.epoch+=1
    assert chunk(http,url,0,DATA).status_code==422
    assert counts(store)==(0,0)


def test_chunk_body_bound_and_media_type(client,monkeypatch):
    http,_,_=client
    url=begin(http)
    monkeypatch.setattr(knowledge_upload,"CHUNK_BYTES",4)
    assert chunk(http,url,0,DATA).status_code==413
    assert http.put(url+"/chunk",params={"offset":0},content=b"abc").status_code==415
    assert http.get(url).json()["received"]==0
