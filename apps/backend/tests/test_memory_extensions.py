import asyncio
import httpx
from nexus.memory import MemoryStore
from nexus import semantic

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
    def handler(request):
        assert request.url.path == "/api/embed"
        return httpx.Response(200,json={"embeddings":[[1,0],[1,0],[0,1]]})
    monkeypatch.setattr(semantic,"client",lambda: httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    assert asyncio.run(semantic.semantic_search(store,"query","local",1))[0]["id"] == first["id"]
