from hashlib import sha256
from io import BytesIO
import json

import pytest
from nexus import knowledge_stream as k


class Bounded(BytesIO):
    def read(self, size=-1):
        assert 0 < size <= k.READ_BYTES
        return super().read(size)


def scan(data, kind="jsonl", **kwargs):
    return k.scan_page(kind, Bounded(data), len(data), sha256(data).hexdigest(), **kwargs)


def test_pages_and_canonicalization():
    data = b"\xef\xbb\xbf" + b"\r\n".join(json.dumps({"z": i, "a": "é"}, ensure_ascii=False).encode() for i in range(205))
    pages = [scan(data, page=i) for i in range(3)]
    assert [p["count"] for p in pages] == [100, 100, 5]
    assert [p["next_page"] for p in pages] == [1, 2, None]
    assert all(p["total_records"] == 205 for p in pages)
    assert [r["ordinal"] for p in pages for r in p["records"]] == list(range(1, 206))
    assert pages[0]["records"][0]["content"] == '{"a":"é","z":0}'
    assert len({p["digest"] for p in pages}) == 3
    assert scan(data)["digest"] == pages[0]["digest"]


def test_txt_exact_boundaries_and_utf8(monkeypatch):
    monkeypatch.setattr(k, "READ_BYTES", 7)
    text = "á🙂\r\n" * 8001
    result = scan(b"\xef\xbb\xbf"+text.encode(), "txt")
    assert "".join(r["content"] for r in result["records"]) == text
    assert [r["content"] for r in result["records"]] == [text[i:i+12000] for i in range(0,len(text),12000)]


def test_large_real_file(tmp_path):
    path = tmp_path/"large.jsonl"
    row = b'{"text":"' + b'x'*10000 + b'"}\n'
    h=sha256()
    with path.open("wb") as f:
        for _ in range(1100):
            f.write(row); h.update(row)
    assert path.stat().st_size > 8*1024*1024
    with path.open("rb") as f:
        result=k.scan_page("jsonl",f,path.stat().st_size,h.hexdigest(),page=10)
    assert result["total_records"]==1100 and result["count"]==100 and result["next_page"] is None


@pytest.mark.parametrize("bad", [b'{"x":1,"x":2}', b'{"x":NaN}', b'[]', b'{}', b'{"x":"\xff"}', b'\x00', b'x'*12001])
def test_late_invalid_data_invalidates_first_page(bad):
    with pytest.raises(ValueError):
        scan(b'{"x":1}\n'*101+bad)


def test_declared_length_and_digest():
    data=b'{"x":1}'
    for size,digest in [(len(data)-1,sha256(data).hexdigest()),(len(data)+1,sha256(data).hexdigest()),(len(data),'a'*64)]:
        with pytest.raises(ValueError):k.scan_page("jsonl",Bounded(data),size,digest)


def test_cancel_and_timeout(monkeypatch):
    with pytest.raises(InterruptedError):scan(b'{"x":1}',cancelled=lambda:True)
    monkeypatch.setattr(k,"TIMEOUT",0)
    with pytest.raises(TimeoutError):scan(b'{"x":1}')


def test_page_and_quota(monkeypatch):
    with pytest.raises(ValueError):scan(b'{"x":1}',page=1)
    monkeypatch.setattr(k,"MAX_CANONICAL_BYTES",10)
    with pytest.raises(ValueError):scan(b'{"x":1}\n{"x":2}')


@pytest.mark.parametrize("kind,size,page", [("sqlite",1,0),("txt",0,0),("txt",k.MAX_FILE_BYTES+1,0),("txt",1,True),("txt",1,-1)])
def test_invalid_declaration(kind,size,page):
    with pytest.raises(ValueError):k.scan_page(kind,Bounded(b'x'),size,'a'*64,page=page)
