import json

import pytest

from nexus import knowledge_ingest as ingest


def test_txt_retains_all_content_beyond_legacy_limit():
    text = "Conhecimento histórico.\n" * 2000
    records = ingest.preview("txt", text.encode("utf-8"))
    assert len(records) > 1
    assert "".join(record.content for record in records) == text
    assert all(len(record.content) <= ingest.MAX_RECORD_CHARS for record in records)
    assert [record.ordinal for record in records] == list(range(1, len(records) + 1))


def test_jsonl_preserves_claims_and_stable_digest():
    first = {"id": "nxk-1", "event_date": "2024", "text": "Fato histórico",
             "source_urls": ["https://example.org"], "status": "histórico"}
    second = dict(reversed(list(first.items())))
    a = ingest.preview("jsonl", json.dumps(first).encode())[0]
    b = ingest.preview("jsonl", json.dumps(second).encode())[0]
    assert json.loads(a.content) == first
    assert a.digest == b.digest
    assert len(a.digest) == 64


def test_utf8_bom_and_blank_lines():
    rows = ingest.preview("jsonl", b'\xef\xbb\xbf{"id":1}\n\n{"id":2}\r\n')
    assert [json.loads(row.content)["id"] for row in rows] == [1, 2]


@pytest.mark.parametrize("data", [
    b'{"valid":true}\ninvalid', b'{"x":1,"x":2}', b'{"x":NaN}',
    b'{"x":1e999}', b'[]', b'{}', b'{"x":"\\ud800"}', b'\xff',
    b'\x00', b'  ', b'',
])
def test_invalid_input_fails_closed(data):
    with pytest.raises(ValueError):
        ingest.preview("jsonl", data)


def test_unsupported_format():
    with pytest.raises(ValueError):
        ingest.preview("sqlite", b"not a database")


def test_limits(monkeypatch):
    monkeypatch.setattr(ingest, "MAX_BYTES", 20)
    with pytest.raises(ValueError):
        ingest.preview("txt", b"x" * 21)
    monkeypatch.setattr(ingest, "MAX_RECORDS", 1)
    with pytest.raises(ValueError):
        ingest.preview("jsonl", b'{"a":1}\n{"b":2}')
    monkeypatch.setattr(ingest, "MAX_RECORD_CHARS", 5)
    with pytest.raises(ValueError):
        ingest.preview("jsonl", b'{"a":1}')
