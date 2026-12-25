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


def test_json_matches_jsonl():
    records = [{"id": 1, "title": "Ciência"}, {"id": 2, "sources": ["https://example.org"]}]
    data = json.dumps(records, ensure_ascii=False).encode()
    lines = "\n".join(json.dumps(r) for r in records).encode()
    assert ingest.preview("json", data) == ingest.preview("jsonl", lines)
    assert ingest.preview("json", b'{"id":1}') == ingest.preview("jsonl", b'{"id":1}')


def test_csv_preserves_text_and_multiline():
    data = 'id,text,source\r\n1,"A, B\r\nC",https://example.org\r\n2,=SUM(1),\r\n'.encode()
    rows = [json.loads(r.content) for r in ingest.preview("csv", data)]
    assert rows == [dict(id="1", text="A, B\r\nC", source="https://example.org"),
                    dict(id="2", text="=SUM(1)", source="")]


def test_xml_preserves_record_content():
    from xml.etree import ElementTree as ET
    data = b'<records>\n<record id="1"><source>https://example.org</source><text>A &amp; B</text></record>\n<record id="2">C</record></records>'
    records = ingest.preview("xml", data)
    assert len(records) == 2
    first = ET.fromstring(records[0].content)
    assert first.attrib == {"id": "1"}
    assert first.findtext("source") == "https://example.org"
    assert first.findtext("text") == "A & B"
    assert ET.fromstring(records[1].content).text == "C"


@pytest.mark.parametrize(("kind", "data"), [
    ("json", b'[]'), ("json", b'[{}, {"id":1}]'), ("json", b'[1]'),
    ("json", b'{"id":1,"id":2}'), ("json", b'{"x":Infinity}'),
    ("csv", b'a,a\n1,2'), ("csv", b'a, \n1,2'), ("csv", b'a,b\n1'),
    ("csv", b'a\n"unterminated'), ("csv", b'a\n'), ("csv", b'a\n1,2'),
    ("xml", b'<!DOCTYPE records SYSTEM "file:///etc/passwd"><records/>'),
    ("xml", b'<!DOCTYPE records [<!ENTITY x "hello">]><records><record>&x;</record></records>'),
    ("xml", b'<records><other/></records>'), ("xml", b'<records/>'),
    ("xml", b'<records>lost<record/></records>'), ("xml", b'<records><record/>lost</records>'),
    ("xml", b'<records attr="lost"><record/></records>'),
    ("xml", b'<records><?process data?><record/></records>'),
    ("xml", b'<records><record><!-- comment --></record></records>'),
    ("xml", b'<records><record></records>'),
    ("xml", b'<records xmlns:x="urn:example"><record>x:name</record></records>'),
])
def test_structured_invalid_inputs(kind, data):
    with pytest.raises(ValueError):
        ingest.preview(kind, data)


def test_aggregate_output_limit(monkeypatch):
    monkeypatch.setattr(ingest, "MAX_OUTPUT_BYTES", 15)
    with pytest.raises(ValueError):
        ingest.preview("csv", b'abcdefgh\n1\n2')


def test_xml_complexity(monkeypatch):
    from nexus import knowledge_formats as formats
    monkeypatch.setattr(formats, "MAX_XML_DEPTH", 2)
    with pytest.raises(ValueError):
        ingest.preview("xml", b'<records><record><nested/></record></records>')
    monkeypatch.setattr(formats, "MAX_XML_NODES", 2)
    with pytest.raises(ValueError):
        ingest.preview("xml", b'<records><record/><record/></records>')
