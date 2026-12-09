from nexus.knowledge_review import release_conflicts
from nexus.learning import LearningStore
from nexus.memory import MemoryStore
from nexus.knowledge_retrieval import RESEARCH_PREFIX, SUMMARY_MARKER

SOURCE = "https://api.github.com/repos/ollama/ollama/releases/123"


def item(identifier, version=None, published=None, source=SOURCE):
    return {"id": identifier, "source": source,
            "reported_metadata": {"version": version, "published_at": published}}


def test_same_release_conflicts_are_review_only():
    rows = [item("a", "v1.2.3", "2026-12-01T10:00:00Z"),
            item("b", "v1.2.4", "2026-12-02T10:00:00Z")]
    report = release_conflicts(rows)
    assert len(report) == 2
    assert {entry["field"] for entry in report} == {"version", "published_at"}
    assert all(entry["status"] == "review_required" for entry in report)
    assert all(entry["source"] == SOURCE for entry in report)
    assert report[1]["values"] == [{"value": "v1.2.3", "record_ids": ["a"]},
                                    {"value": "v1.2.4", "record_ids": ["b"]}]


def test_evolution_and_incomplete_metadata_are_not_conflicts():
    assert release_conflicts([item("a", "v1"), item("b", "v2", source=SOURCE+"4")]) == []
    assert release_conflicts([item("a", "v1"), item("b", "v1")]) == []
    assert release_conflicts([item("a", "v1"), item("b", "../invalid")]) == []
    assert release_conflicts([item("a", published="2026-12-01T10:00:00Z"),
                              item("b", published="2026-99-01T10:00:00Z")]) == []
    assert release_conflicts([item("a", "v1", source="https://example.com"),
                              item("b", "v2", source="https://example.com")]) == []


def test_conflict_report_uses_only_active_approved_records(tmp_path):
    path = tmp_path/"knowledge.db"
    path.touch()
    memory = MemoryStore(path)
    memory.initialize()
    store = LearningStore(path)
    ids = []
    for version in ("v1", "v2", "v3"):
        text = RESEARCH_PREFIX+SOURCE+"\nVersão: "+version+SUMMARY_MARKER+"Ollama."
        proposal = store.propose("knowledge", text, SOURCE, 0.0)
        ids.append(proposal["id"])
        if version != "v3":
            store.review(proposal["id"], "approved", "reviewed")
    report = store.knowledge_review_plan()
    assert len(report["metadata_conflicts_on_page"]) == 1
    values = report["metadata_conflicts_on_page"][0]["values"]
    assert [entry["value"] for entry in values] == ["v1", "v2"]
    assert memory.delete(ids[0])
    assert store.knowledge_review_plan()["metadata_conflicts_on_page"] == []
    assert store.get(ids[2])["state"] == "pending"
