import json

import pytest
from nexus.knowledge_retrieval import excerpt, match_score, reported_metadata, reviewed_text
from nexus.knowledge_import_reference import reference

SOURCE = "knowledge-import:v1:jsonl:" + "a" * 64


def record(**fields):
    base = dict(schema_version="1.0", id="nxk-1", title="Saturno", text="Observação astronômica.",
                event_date="2024-02-29", date_precision="day", source_urls=["https://example.org/observation"],
                status="histórico", reviewed_on="1900-01-01")
    base.update(fields)
    return json.dumps(base, ensure_ascii=False)


def test_structured_context():
    data = record()
    assert reviewed_text(data, SOURCE) == "Saturno\nData do evento informada: 2024-02-29\nObservação astronômica."
    assert match_score(data, SOURCE, ["astronomica", "2024"]) == 4
    assert "source_urls" not in excerpt(data, SOURCE, ["saturno"])
    meta = reported_metadata(data, SOURCE)
    assert meta == {"import_schema": "1.0", "source_claims_verified": False,
                    "reported_event_date": "2024-02-29", "reported_date_precision": "day",
                    "reported_source_urls": ["https://example.org/observation"],
                    "reported_record_id": "nxk-1", "reported_status": "histórico"}


@pytest.mark.parametrize("value,precision,valid", [("2024", "year", True), ("2024-12", "month", True),
    ("2024-04/2024-05", "interval", True), ("2023-02-29", "day", False),
    ("2024-13", "month", False), ("2024-01", "day", False),
    ("2024-05/2024-04", "interval", False), ("2024", [], False)])
def test_event_dates(value, precision, valid):
    meta = reported_metadata(record(event_date=value, date_precision=precision), SOURCE)
    assert ("reported_event_date" in meta) is valid


def test_links_bounded_and_inert():
    data = record(source_urls=["file:///etc/passwd", "https://user:pw@example.org", "javascript:alert(1)",
                               "https://example.org/\ninvalid", "https://a.example", "https://a.example",
                               "https://b.example", "https://c.example", "https://ignored.example"])
    assert reported_metadata(data, SOURCE)["reported_source_urls"] == ["https://a.example", "https://b.example", "https://c.example"]


@pytest.mark.parametrize("data,source", [(record(), "user"), (record(), "knowledge-import:v1:txt:"+"a"*64),
    (record(schema_version="2.0"), SOURCE), (record(text=[]), SOURCE), ("invalid JSON", SOURCE)])
def test_generic_fallback(data, source):
    assert reference(data, source) is None
    assert reviewed_text(data, source) == data
    assert reported_metadata(data, source) == {}


def test_existing_research_wrapper():
    source = "https://example.org/release"
    data = "Proposta de conhecimento (revisão obrigatória)\nFonte: " + source + "\nVersão: v1.2.3\nResumo fornecido pelo usuário:\nSaturno"
    assert reviewed_text(data, source) == "Saturno"
    assert reported_metadata(data, source) == {"version": "v1.2.3"}
