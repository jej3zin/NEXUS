from nexus.knowledge_retrieval import (
    RESEARCH_PREFIX, SUMMARY_MARKER, excerpt, match_score,
    reported_metadata, reviewed_text, terms_for,
)
from nexus.learning import LearningStore
from nexus.memory import MemoryStore

SOURCE = "https://api.github.com/repos/ollama/ollama/releases/123"
SUMMARY = "O Ollama ganhou uma função de AVALIAÇÃO."
HEADER = (RESEARCH_PREFIX + SOURCE +
          "\nCapturado em: 2026-12-09T14:00:00+00:00"
          "\nPublicação informada: 2026-12-08T11:30:00Z"
          "\nVersão: v1.2.3\nSHA-256: " + "a"*64)
CONTENT = HEADER + SUMMARY_MARKER + SUMMARY


def test_portuguese_search_and_summary():
    assert terms_for("Qual a última versão do Ollama?") == ["ollama"]
    assert terms_for("AVALIAÇÃO avaliação") == ["avaliacao"]
    assert reviewed_text(CONTENT, SOURCE) == SUMMARY
    assert match_score(CONTENT, SOURCE, ["avaliacao"]) == 2
    assert match_score(CONTENT, SOURCE, ["capturado"]) == 0
    assert match_score(CONTENT, SOURCE, ["github"]) == 1
    assert "SHA-256" not in excerpt(CONTENT, SOURCE, ["ollama"])
    assert "AVALIAÇÃO" in excerpt(CONTENT, SOURCE, ["avaliacao"])
    assert reviewed_text(CONTENT, "different") == CONTENT
    assert "Saturno: fato revisado" in excerpt("x"*500+" Saturno: fato revisado.", "user", ["saturno"])
    assert len(excerpt("x"*1000+" Saturno "+"z"*500, "user", ["saturno"])) <= 320
    assert len(terms_for("aaaa bbbb cccc dddd eeee ffff gggg hhhh iiii")) == 8


def test_reported_metadata_kept_separate():
    assert reported_metadata(CONTENT, SOURCE) == {
        "captured_at": "2026-12-09T14:00:00+00:00",
        "published_at": "2026-12-08T11:30:00Z",
        "version": "v1.2.3",
    }
    assert reported_metadata(CONTENT, "different") == {}
    assert "version" not in reported_metadata(
        CONTENT.replace("Versão: v1.2.3", "Versão: v1.2.3\nVersão: v2.0"), SOURCE)
    assert reported_metadata(CONTENT+"\nVersão: v9.9", SOURCE)["version"] == "v1.2.3"


def test_store_retrieves_approved_summary_not_header(tmp_path):
    path = tmp_path/"knowledge.db"
    path.touch()
    memory = MemoryStore(path)
    memory.initialize()
    store = LearningStore(path)
    item = store.propose("knowledge", CONTENT, SOURCE, 0.9)
    store.review(item["id"], "approved", "checked")
    pending = store.propose("knowledge", SUMMARY, SOURCE, 0.9)
    rows = store.search_approved_knowledge("Avaliação")
    assert [row["id"] for row in rows] == [item["id"]]
    assert rows[0]["text"] == SUMMARY
    assert rows[0]["reported_metadata"]["version"] == "v1.2.3"
    assert store.search_approved_knowledge("capturado") == []
    assert store.get(pending["id"])["state"] == "pending"
