from fastapi.testclient import TestClient

from nexus.main import app


def test_memory_graph_filters_and_selects_without_writes(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    graph_path = "/api/v1/advanced-memory/graph"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(graph_path).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(graph_path).json()["nodes"] == []

        store = app.state.memory
        advanced = app.state.advanced_memory
        guardian = app.state.core.guardian
        first = store.add("Primeira nota " + "x" * 200)
        second = store.add("Segunda nota")
        isolated = store.add("Nota isolada")
        archived = store.add("Segredo arquivado")
        for item in (first, second, archived):
            advanced.entity(guardian, item["id"], "Projeto", "Usuário", True)
        advanced.link(guardian, first["id"], second["id"], "supports", "Usuário", True)
        advanced.classify(guardian, archived["id"], "archived", False, None, 0, True)

        snapshot = client.get(graph_path).json()
        assert {node["id"] for node in snapshot["nodes"]} == {first["id"], second["id"], isolated["id"]}
        assert {edge["kind"] for edge in snapshot["edges"]} == {"registered", "topic"}
        assert all({edge["left"], edge["right"]} == {first["id"], second["id"]} for edge in snapshot["edges"])
        assert max(len(node["excerpt"]) for node in snapshot["nodes"]) == 100
        assert len(client.get(graph_path, params={"q": "projeto"}).json()["nodes"]) == 2
        assert client.get(graph_path, params={"q": "isolada"}).json()["nodes"] == [
            {"id": isolated["id"], "excerpt": isolated["content"], "source": isolated["source"],
             "created_at": isolated["created_at"], "pinned": False, "uses": 0},
        ]

        detail = client.get(f"{graph_path}/{first['id']}/detail").json()
        assert detail["content"] == first["content"]
        assert detail["source"] == first["source"]
        assert detail["topics"] == ["projeto"]
        assert detail["revision"] == 0 and not detail["pinned"]
        assert first["id"] in {node["id"] for node in client.get(graph_path, params={"q": first["created_at"][:10]}).json()["nodes"]}
        assert client.get(f"{graph_path}/{archived['id']}/detail").status_code == 404
        assert len(advanced.graph(guardian, first["id"])["edges"]) == 1
        assert len(store.export()) == 4

        guardian.set_stopped(True)
        assert client.get(graph_path).status_code == 403
        assert client.get(f"{graph_path}/{first['id']}/detail").status_code == 403


def test_memory_graph_pages_large_collections(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        for number in range(65):
            app.state.memory.add(f"Nota {number}")
        path = "/api/v1/advanced-memory/graph"
        first = client.get(path, params={"limit": 60}).json()
        assert len(first["nodes"]) == 60
        assert first["next_offset"] == 60
        last = client.get(path, params={"limit": 60, "offset": 60}).json()
        assert len(last["nodes"]) == 5
        assert last["next_offset"] is None
        assert not ({n["id"] for n in first["nodes"]} & {n["id"] for n in last["nodes"]})
        assert client.get(path, params={"limit": 61}).status_code == 422


def test_graph_tracks_changes_and_declared_confidence(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        path = "/api/v1/advanced-memory/graph"
        store = app.state.memory
        advanced = app.state.advanced_memory
        guardian = app.state.core.guardian
        first = store.add("Original")
        second = store.add("Relacionada")
        advanced.link(guardian, first["id"], second["id"], "relates", "Usuário", True)
        record = advanced.get(guardian, first["id"])
        updated = advanced.change_content(guardian, first["id"], "Revisada", record["digest"], record["revision"], "Correção", True)
        assert client.get(f"{path}/{first['id']}/detail").json()["content"] == "Revisada"
        assert client.get(f"{path}/{first['id']}/detail").json()["declared_confidence"] is None
        advanced.delete(guardian, first["id"], updated["digest"], updated["revision"], True)
        graph = client.get(path).json()
        assert [node["id"] for node in graph["nodes"]] == [second["id"]]
        assert graph["edges"] == []
        assert client.get(f"{path}/{first['id']}/detail").status_code == 404


def test_reviewed_origin_requires_review_identity_content_and_permission(tmp_path, monkeypatch):
    from nexus.guardian import Policy

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        learning = app.state.learning
        proposal = learning.propose("knowledge", "Mesmo texto", "observação", 0.8)
        learning.review(proposal["id"], "approved", "Conferido localmente")
        source = "learning:" + proposal["id"]
        for label in (source, " NeXuS ", "LEARNING:qualquer"):
            assert client.post("/api/v1/memories", json={"content": "Texto", "source": label}).status_code == 422
        # Prior releases accepted arbitrary source labels, including exact copies.
        legacy = app.state.memory.add("Mesmo texto", source)
        graph = "/api/v1/advanced-memory/graph"
        audited = client.get(graph + "/" + proposal["id"] + "/detail").json()
        assert audited["reviewed_origin"] and audited["declared_confidence"] == 0.8
        assert audited["review_reason"] == "Conferido localmente"
        unbound = client.get(graph + "/" + legacy["id"] + "/detail").json()
        assert not unbound["reviewed_origin"] and unbound["declared_confidence"] is None
        nodes = {node["id"]: node for node in client.get(graph).json()["nodes"]}
        assert nodes[proposal["id"]]["reviewed_origin"] and not nodes[legacy["id"]].get("reviewed_origin")
        guardian = app.state.core.guardian
        old = guardian.policy
        monkeypatch.setattr(guardian, "policy", Policy(old.allowed - {"learning.read"}, old.approval_required))
        redacted = client.get(graph + "/" + proposal["id"] + "/detail").json()
        assert redacted["review_reason"] is None and redacted["declared_confidence"] is None
        assert not redacted["reviewed_origin"]
