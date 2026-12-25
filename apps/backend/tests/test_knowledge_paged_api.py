from hashlib import sha256
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nexus import knowledge_import_api, knowledge_upload
from test_knowledge_stage import Store, Guardian, counts


PREFIX = "/api/v1/learning/knowledge/imports"
DATA = b"\n".join(b'{"id":%d}' % i for i in range(105))


@pytest.fixture
def client(tmp_path):
    g = Guardian()
    g.policy = SimpleNamespace(evaluate=lambda action: "deny" if action in g.denied else "allow")
    store = Store(tmp_path/"db")
    app = FastAPI()
    app.include_router(knowledge_import_api.router)
    app.state.core = SimpleNamespace(guardian=g)
    app.state.learning = store
    uploads = knowledge_upload.Uploads(g, directory=tmp_path)
    app.state.knowledge_uploads = uploads
    with TestClient(app) as http:
        yield http, store, g
    uploads.close()


def uploaded(http):
    result = http.post(PREFIX+"/uploads", params=dict(kind="jsonl",size=len(DATA),file_digest=sha256(DATA).hexdigest(),paged="true"))
    assert result.status_code == 201
    url = PREFIX+"/uploads/"+result.json()["upload_id"]
    result = http.put(url+"/chunk",params={"offset":0},content=DATA,headers={"Content-Type":"application/octet-stream"})
    assert result.status_code==200
    return url


def test_paged_review(client):
    http,store,_=client
    url=uploaded(http)
    assert http.post(url+"/preview").status_code==422
    assert http.post(url+"/pages/2/preview").status_code==422
    for page, count in [(0,100),(1,5)]:
        path=url+f"/pages/{page}"
        result=http.post(path+"/preview")
        assert result.status_code==200
        pre=result.json()
        assert pre["count"]==count and pre["total_records"]==105
        assert pre["source"].endswith(f":p{page:02d}")
        assert http.post(path+"/stage",params={"digest":pre["digest"]}).status_code==422
        assert http.post(path+"/stage",params={"digest":"a"*64,"confirmed":"true"}).status_code==422
        receipt=http.post(path+"/stage",params={"digest":pre["digest"],"confirmed":"true"})
        assert receipt.status_code==201 and receipt.json()["created"]==count
        assert http.post(path+"/stage",params={"digest":pre["digest"],"confirmed":"true"}).json()["skipped"]==count
        review=http.get(PREFIX+"/review",params={"source":pre["source"]}).json()
        assert review["count"]==count
        assert http.post(PREFIX+"/review",json=dict(source=pre["source"],digest=review["digest"],note="reviewed",confirmed=True)).status_code==200
    assert counts(store)==(105,105)


def test_denial_and_discard(client):
    http,store,g=client
    url=uploaded(http)
    pre=http.post(url+"/pages/0/preview").json()
    g.denied.add("learning.write")
    assert http.post(url+"/pages/0/stage",params={"digest":pre["digest"],"confirmed":"true"}).status_code==403
    assert counts(store)==(0,0)
    g.denied.clear()
    assert http.delete(url).status_code==200
    assert http.post(url+"/pages/0/preview").status_code==422
