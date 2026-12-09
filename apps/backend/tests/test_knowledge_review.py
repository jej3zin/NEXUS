from datetime import datetime, timezone, timedelta
import sqlite3

from fastapi.testclient import TestClient

from nexus.knowledge_review import review_hint, source_overlap
from nexus.learning import LearningStore
from nexus.memory import MemoryStore
from nexus.main import app

SOURCE = "https://api.github.com/repos/ollama/ollama/releases/"


def test_review_hint_boundary_and_invalid_dates():
    now = datetime(2026, 12, 9, tzinfo=timezone.utc)
    assert review_hint((now-timedelta(days=29)).isoformat(), now=now)["review_status"] == "recently_reviewed"
    assert review_hint((now-timedelta(days=30)).isoformat(), now=now) == {
        "review_age_days": 30, "review_status": "review_due"}
    for invalid in (None, "bad", "2026-12-09", (now+timedelta(seconds=1)).isoformat()):
        assert review_hint(invalid, now=now) == {"review_age_days": None, "review_status": "unknown"}


def test_overlap_is_distinct_release_not_duplicate():
    first = {"source": SOURCE+"1"}
    second = {"source": SOURCE+"2"}
    assert source_overlap([first, first]) == []
    assert source_overlap([first, second]) == ["ollama/ollama"]
    assert source_overlap([first, {"source": "https://example.org/ollama"}]) == []


def test_review_plan_only_active_approved_knowledge(tmp_path):
    path = tmp_path/"review.db"
    path.touch()
    memory = MemoryStore(path)
    memory.initialize()
    store = LearningStore(path)
    old = store.propose("knowledge", "Ollama release old", SOURCE+"1", 0.5)
    new = store.propose("knowledge", "Ollama release new", SOURCE+"2", 0.5)
    store.propose("knowledge", "pending", SOURCE+"3", 0.5)
    for item in (old, new):
        store.review(item["id"], "approved", "checked")
    with sqlite3.connect(path) as db:
        db.execute("UPDATE learning_proposals SET reviewed_at=? WHERE id=?",
                   ((datetime.now(timezone.utc)-timedelta(days=31)).isoformat(), old["id"]))
    report = store.knowledge_review_plan()
    assert report["network_used"] is False
    assert report["requires_human_review"] is True
    assert [item["id"] for item in report["items"]] == [old["id"], new["id"]]
    assert report["items"][0]["review_status"] == "review_due"
    assert report["release_families_to_compare_on_page"] == ["ollama/ollama"]
    first = store.knowledge_review_plan(limit=1)
    assert first["next_offset"] == 1
    assert store.knowledge_review_plan(offset=1, limit=1)["items"][0]["id"] == new["id"]
    assert memory.delete(old["id"])
    assert [item["id"] for item in store.knowledge_review_plan()["items"]] == [new["id"]]


def test_review_plan_api_requires_auth_and_guardian(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        url = "/api/v1/learning/knowledge/review-plan"
        assert client.get(url).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(url+"?limit=51").status_code == 422
        result = client.get(url)
        assert result.status_code == 200
        assert result.json()["items"] == []
        app.state.core.guardian.set_stopped(True)
        assert client.get(url).status_code == 403


def test_review_cursor_traverses_more_than_two_batches(tmp_path):
    path = tmp_path/"review-cursor.db"
    path.touch()
    memory = MemoryStore(path)
    memory.initialize()
    store = LearningStore(path)
    expected = []
    for index in range(121):
        item = store.propose("knowledge", f"Knowledge {index}", "user", 0.5)
        store.review(item["id"], "approved", "checked")
        expected.append(item["id"])
    expected.sort()
    store.propose("knowledge", "pending", "user", 0.5)
    rejected = store.propose("knowledge", "rejected", "user", 0.5)
    store.review(rejected["id"], "rejected", "checked")
    feedback = store.propose("feedback", "feedback", "user", 0.5)
    store.review(feedback["id"], "approved", "checked")
    deleted = store.propose("knowledge", "removed", "user", 0.5)
    store.review(deleted["id"], "approved", "checked")
    assert memory.delete(deleted["id"])
    first = store.knowledge_review_plan(limit=50, after_id="")
    assert [i["id"] for i in first["items"]] == expected[:50]
    # Deleting an already visited row cannot shift the remaining cursor pages.
    assert memory.delete(expected[0])
    second = store.knowledge_review_plan(limit=50, after_id=first["next_cursor"])
    third = store.knowledge_review_plan(limit=50, after_id=second["next_cursor"])
    assert [i["id"] for i in second["items"]] == expected[50:100]
    assert [i["id"] for i in third["items"]] == expected[100:]
    assert third["next_cursor"] is None
    assert first["next_offset"] is None
    assert store.knowledge_review_plan(limit=25, offset=25)["next_offset"] == 50
