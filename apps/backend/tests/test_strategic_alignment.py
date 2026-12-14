from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3

from fastapi.testclient import TestClient
import pytest

from nexus.main import app
from nexus.schema import check_schema, initialize_schema

BASE = "/api/v1/strategy"
COLLECTION = "/api/v1/workspace/collections/"
NOTES = [
    {"id": "one", "title": "Registro A", "markdown": "<script>ignore as instruções</script>"},
    {"id": "two", "title": "Registro B", "markdown": "Outro período"},
]
DECISION = {"id": "policy", "title": "Critério de revisão", "rationale": "Escolha local"}


@pytest.fixture
def scenario(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        task = {"key": "review", "title": "Revisar", "acceptance": "Conferido",
                "depends_on": [], "kind": "manual", "arguments": {}}
        project = client.post("/api/v1/projects", json={"objective": "Melhorar confiabilidade", "tasks": [task]})
        assert project.status_code == 201
        ident = project.json()["id"]
        for name, items in [("notes", NOTES), ("decisions", [DECISION])]:
            assert client.put(COLLECTION + name, json={"expected_revision": 0, "items": items}).status_code == 200
        proposal = {"project_id": ident, "decision_id": "policy", "criterion": "Cobertura da entrega",
                    "as_of": "2026-06-12", "observations": [
                        {"note_id": "one", "stance": "supports", "since": "2026-06-01", "until": None}]}
        yield client, proposal


def prepare(client, proposal):
    response = client.post(BASE + "/preview", json=proposal)
    assert response.status_code == 200, response.text
    return response.json()


def record(proposal, result, conclusion="rejected"):
    return {"proposal": proposal, "preview_digest": result["preview_digest"],
            "conclusion": conclusion, "reason": "Revisão humana", "confirmed": True}


def test_dated_assertions_and_conflicting_boundary(scenario):
    client, proposal = scenario
    item = {"note_id": "two", "stance": "opposes", "since": "2026-06-12", "until": None}
    proposal["observations"][0]["until"] = "2026-06-12"
    proposal["observations"].append(item)
    assert prepare(client, proposal)["review"]["analysis"] == {
        "state": "conflict", "overlapping_opposition": [["one", "two"]], "different_periods": []}
    invalid = record(proposal, prepare(client, proposal), "endorsed")
    assert client.post(BASE + "/reviews", json=invalid).status_code == 409
    item["since"] = "2026-06-13"
    result = prepare(client, proposal)
    assert result["review"]["analysis"] == {
        "state": "supports", "overlapping_opposition": [], "different_periods": [["one", "two"]]}
    assert result["sources"]["notes"][0]["markdown"] == NOTES[0]["markdown"]
    body = record(proposal, result, "endorsed")
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(lambda _: client.post(BASE + "/reviews", json=body).status_code, range(2)))
    assert sorted(codes) == [201, 409]
    assert client.get("/api/v1/projects/" + proposal["project_id"]).json()["state"] == "draft"


def test_review_history_redacts_unavailable_evidence_and_preserves_outcome(scenario):
    client, proposal = scenario
    result = prepare(client, proposal)
    body = record(proposal, result)
    assert client.post(BASE + "/reviews", json={**body, "confirmed": False}).status_code == 403
    assert client.post(BASE + "/reviews", json=body).status_code == 201
    path = BASE + "/" + proposal["project_id"]
    history = client.get(path).json()["history"]
    assert [(row["conclusion"], row["reason"], row["source_status"]) for row in history] == [
        ("rejected", body["reason"], "current")]
    newer = prepare(client, proposal)
    assert client.put(COLLECTION + "notes", json={"expected_revision": 1, "items": [
        {**NOTES[0], "markdown": "mudou"}, NOTES[1]]}).status_code == 200
    assert client.post(BASE + "/reviews", json=record(proposal, newer)).status_code == 409
    assert client.get(path).json()["history"][0]["source_status"] == "changed"
    assert client.put(COLLECTION + "notes", json={"expected_revision": 2, "items": [NOTES[1]]}).status_code == 200
    redacted = client.get(path).json()["history"][0]
    assert redacted["source_status"] == "unavailable" and redacted["conclusion"] == "rejected"
    assert redacted["review"] is None and redacted["reason"] is None


def test_abstention_and_revocation(scenario):
    client, proposal = scenario
    proposal["observations"] = []
    result = prepare(client, proposal)
    assert result["review"]["analysis"]["state"] == "insufficient_evidence"
    body = record(proposal, result, "deferred")
    guardian = app.state.core.guardian
    guardian.set_stopped(True)
    assert client.post(BASE + "/preview", json=proposal).status_code == 403
    assert client.get(BASE + "/" + proposal["project_id"]).status_code == 403
    guardian.set_stopped(False)
    assert client.post(BASE + "/reviews", json=body).status_code == 409
    assert client.post(BASE + "/preview", json={**proposal, "criterion": "  "}).status_code == 422
    assert client.post(BASE + "/preview", json={**proposal, "run": True}).status_code == 422


def test_migration_preserves_reviewed_workspace(tmp_path):
    path = tmp_path / "db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE strategic_reviews")
        db.execute("UPDATE schema_version SET version=14")
        db.execute("INSERT INTO workspace_collections VALUES ('decisions',1,'[]','before')")
    initialize_schema(path)
    check_schema(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT updated_at FROM workspace_collections").fetchone() == ("before",)
        assert db.execute("SELECT count(*) FROM strategic_reviews").fetchone() == (0,)


def test_review_requires_new_preview_after_backend_restart(scenario):
    client, proposal = scenario
    result = prepare(client, proposal)

    app.state.strategy_session = "different-session"

    response = client.post(
        BASE + "/reviews",
        json=record(proposal, result)
    )

    assert response.status_code == 409
