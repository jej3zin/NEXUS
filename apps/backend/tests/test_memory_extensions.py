import asyncio
import httpx
from nexus.memory import MemoryStore
from nexus import semantic, memory_vectors
from nexus.guardian import RuntimeGuardian, Policy

def test_vault(tmp_path):
    store = MemoryStore(tmp_path/"db")
    store.initialize()
    item = store.add("local")
    vault = tmp_path/"Vault"
    assert store.sync_markdown(vault) == 1
    note = vault/(item["id"]+".md")
    note.write_text("edited")
    assert store.sync_markdown(vault) == 0
    assert note.read_text() == "edited"

def test_semantic(tmp_path, monkeypatch):
    store = MemoryStore(tmp_path/"db")
    store.initialize()
    first = store.add("first")
    store.add("second")
    guardian = RuntimeGuardian(store.path, Policy(allowed=frozenset({"memory.read","models.read","chat.generate"})))
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local", "digest": "a"*64}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        assert request.url.path == "/api/embed"
        return httpx.Response(200,json={"embeddings":[[1,0],[1,0],[0,1]]})
    monkeypatch.setattr(memory_vectors,"admit",lambda _: None)
    monkeypatch.setattr(memory_vectors,"client",lambda: httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    assert asyncio.run(semantic.semantic_search(store,"query","local",1,guardian))[0]["id"] == first["id"]


def test_remote_alias_never_receives_memory_for_embedding(tmp_path, monkeypatch):
    import pytest

    store = MemoryStore(tmp_path / "db")
    store.initialize()
    store.add("texto reservado")
    guardian = RuntimeGuardian(store.path, Policy(allowed=frozenset({"memory.read", "models.read", "chat.generate"})))
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local-alias", "digest": "a" * 64}]})
        assert request.url.path == "/api/show"
        return httpx.Response(200, json={"remote_model": "external-embedding"})

    monkeypatch.setattr(memory_vectors, "admit", lambda _: None)
    monkeypatch.setattr(memory_vectors, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)))
    with pytest.raises(PermissionError):
        asyncio.run(semantic.semantic_search(store, "query", "local-alias", 1, guardian))
    assert calls == ["/api/tags", "/api/show"]


def test_vault_exports_all_pages_and_preserves_edits(tmp_path):
    store = MemoryStore(tmp_path / "db")
    store.initialize()
    vault = tmp_path / "Vault"
    assert store.sync_markdown(vault) == 0
    items = [store.add(f"Memory {i}") for i in range(100)]
    assert store.sync_markdown(vault) == 100
    first = vault / (items[0]["id"] + ".md")
    first.write_text("external edit")
    later = [store.add(f"Later {i}") for i in range(105)]
    assert store.sync_markdown(vault) == 105
    assert len(list(vault.glob("*.md"))) == 205
    assert first.read_text() == "external edit"
    assert (vault / (later[-1]["id"] + ".md")).read_text().endswith("Later 104")
    assert store.sync_markdown(vault) == 0


def test_vault_revocation_before_publication_leaves_no_partial_note(tmp_path):
    import pytest
    store = MemoryStore(tmp_path / "db")
    store.initialize()
    store.add("private")
    vault = tmp_path / "Vault"
    calls = 0
    def check():
        nonlocal calls
        calls += 1
        if calls == 3:
            raise PermissionError("revoked")
    with pytest.raises(PermissionError):
        store.sync_markdown(vault, check=check)
    assert list(vault.iterdir()) == []
    assert store.sync_markdown(vault) == 1


def test_vault_publication_failure_is_retryable(tmp_path, monkeypatch):
    import os
    import pytest
    store = MemoryStore(tmp_path / "db")
    store.initialize()
    store.add("private")
    vault = tmp_path / "Vault"
    def fail(*args, **kwargs):
        raise OSError("simulated write failure")
    with monkeypatch.context() as patch:
        patch.setattr(os, "link", fail)
        with pytest.raises(OSError):
            store.sync_markdown(vault)
    assert list(vault.iterdir()) == []
    assert store.sync_markdown(vault) == 1


def test_vault_rejects_symlink_directory(tmp_path):
    import pytest
    store = MemoryStore(tmp_path / "db")
    store.initialize()
    store.add("private")
    external = tmp_path / "external"
    external.mkdir()
    vault = tmp_path / "Vault"
    vault.symlink_to(external, target_is_directory=True)
    with pytest.raises((OSError, ValueError)):
        store.sync_markdown(vault)
    assert list(external.iterdir()) == []
