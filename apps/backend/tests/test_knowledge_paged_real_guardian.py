"""Exercise paged HTTP ingestion with real Guardian, SQLite and temporary files."""
from contextlib import closing
from hashlib import sha256
import json

from test_knowledge_http_real_guardian import services, counts, PREFIX, HEADERS
from nexus import knowledge_paged, knowledge_stream, knowledge_upload


def data_file(count, width=0):
    return b"\n".join(json.dumps({"id": i, "text": "x" * width}).encode()
                      for i in range(count))


def upload(client, data):
    result = client.post(PREFIX + "/uploads", params={"kind": "jsonl", "size": len(data),
                         "file_digest": sha256(data).hexdigest(), "paged": "true"})
    assert result.status_code == 201
    url = PREFIX + "/uploads/" + result.json()["upload_id"]
    for offset in range(0, len(data), knowledge_upload.CHUNK_BYTES):
        result = client.put(url + "/chunk", params={"offset": offset},
                            content=data[offset:offset+knowledge_upload.CHUNK_BYTES], headers=HEADERS)
        assert result.status_code == 200
    assert result.json()["complete"]
    return url


def preview(client, url, page):
    response = client.post(f"{url}/pages/{page}/preview")
    assert response.status_code == 200
    return response.json()


def stage(client, url, page, digest):
    return client.post(f"{url}/pages/{page}/stage", params={"digest": digest, "confirmed": "true"})


def test_independent_page_review(services):
    client, _, _, connect, _ = services
    data = data_file(101)
    url = upload(client, data)
    first, second = preview(client, url, 0), preview(client, url, 1)
    assert first["count"] == 100 and first["next_page"] == 1
    assert second["count"] == 1 and second["next_page"] is None
    assert first["total_records"] == second["total_records"] == 101
    assert second["records"][0]["ordinal"] == 101
    assert first["file_digest"] == second["file_digest"] == sha256(data).hexdigest()
    assert first["source"] != second["source"] and first["digest"] != second["digest"]
    assert client.post(url + "/preview").status_code == 422
    assert client.post(url + "/pages/2/preview").status_code == 422
    assert stage(client, url, 1, first["digest"]).status_code == 422
    assert counts(connect) == (0, 0)
    for page, result in enumerate((first, second)):
        receipt = stage(client, url, page, result["digest"])
        assert receipt.status_code == 201 and receipt.json()["created"] == result["count"]
        assert stage(client, url, page, result["digest"]).json()["skipped"] == result["count"]
    assert counts(connect) == (101, 0)
    review = client.get(PREFIX + "/review", params={"source": second["source"]}).json()
    response = client.post(PREFIX + "/review", json={"source": second["source"], "digest": review["digest"],
                           "note": "Reviewed second page", "confirmed": True})
    assert response.status_code == 200 and response.json()["approved"] == 1
    assert counts(connect) == (101, 1)
    with closing(connect()) as db:
        assert db.execute("SELECT content FROM memories").fetchone()[0] == '{"id":100,"text":""}'
    assert client.delete(url).json() == {"discarded": True}


def test_later_corruption_invalidates_earlier_page(services):
    client, _, _, connect, uploads = services
    data = data_file(101)
    url = upload(client, data)
    good = preview(client, url, 0)
    key = url.rsplit("/", 1)[1]
    item = uploads.sessions[key]
    # Simulate corruption after the reviewed first page, retaining file size.
    item.file.seek(len(data)-2)
    item.file.write(b"!")
    assert client.post(url + "/pages/0/preview").status_code == 422
    assert stage(client, url, 0, good["digest"]).status_code == 422
    assert counts(connect) == (0, 0)
    assert not uploads.processing
    assert client.delete(url).json() == {"discarded": True}


def test_revocation_after_scan_prevents_publication(services, monkeypatch):
    client, _, controller, connect, uploads = services
    url = upload(client, data_file(101))
    good = preview(client, url, 0)
    original = knowledge_stream.scan_page

    def revoke(*args, **kwargs):
        result = original(*args, **kwargs)
        controller.set_stopped(True)
        controller.set_stopped(False)
        return result

    monkeypatch.setattr(knowledge_paged.knowledge_stream, "scan_page", revoke)
    assert stage(client, url, 0, good["digest"]).status_code == 403
    assert counts(connect) == (0, 0)
    assert not uploads.processing
    uploads.cleanup()
    assert not uploads.sessions


def test_large_paged_upload_over_legacy_limit(services):
    client, _, _, connect, _ = services
    data = data_file(850, 10000)
    assert 8*1024*1024 < len(data) < 64*1024*1024
    url = upload(client, data)
    result = preview(client, url, 8)
    assert result["count"] == 50 and result["total_records"] == 850
    assert result["records"][0]["ordinal"] == 801 and result["next_page"] is None
    assert stage(client, url, 8, result["digest"]).status_code == 201
    assert counts(connect) == (50, 0)
    assert client.delete(url).json() == {"discarded": True}
