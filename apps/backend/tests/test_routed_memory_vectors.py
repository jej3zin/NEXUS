import asyncio
from contextlib import closing
from types import SimpleNamespace

import pytest

from nexus import routed_memory_vectors as routed
from nexus import model_router_runtime as runtime
from nexus.advanced_memory import AdvancedMemory
from nexus.guardian import Policy, RuntimeGuardian
from nexus.memory import MemoryStore
from nexus.model_router import ModelCatalog


class Provider:
    def __init__(self, provider_id, guardian, dimensions=2):
        self.provider_id = provider_id
        self.guardian = guardian
        self.dimensions = dimensions
        self.revoke = False

    async def installed(self):
        return [{"name": "embedding", "digest": "a"*64}]

    async def embed(self, name, value, context):
        assert name == "embedding"
        if self.revoke:
            self.guardian.set_stopped(True)
            self.guardian.set_stopped(False)
        return [1.0] * self.dimensions


@pytest.fixture
def env(tmp_path, monkeypatch):
    path = tmp_path / "memory.db"
    memory = MemoryStore(path)
    memory.initialize()
    store = AdvancedMemory(path)
    g = RuntimeGuardian(path, Policy(allowed=frozenset({
        "memory.read", "memory.write", "memory.delete", "models.read", "models.configure",
        "models.embed", "resources.read", "guardian.stop", "guardian.resume"})))
    profile = dict(name="embedding", digest="a"*64, tasks=["embedding"], context_tokens=4096,
                   quantization="Q4", device="cpu", ram_mib=512, vram_mib=0, quality=3, latency=3)
    catalogs = {}
    for provider in ("ollama", "llamacpp", "localai"):
        catalog = ModelCatalog(path, provider)
        catalog.save(g, profile, [{"name": "embedding", "digest": "a"*64}], 0, True)
        catalogs[provider] = catalog
    monkeypatch.setattr(runtime, "snapshot", lambda root: {"ram": {"available": 4096*1024**2}})
    monkeypatch.setattr(runtime, "gpu_snapshot", lambda: [])
    monkeypatch.setattr(routed, "generation", asyncio.Semaphore(1))
    return memory, store, g, catalogs


def rebuild(env, provider, context=2048):
    _, store, g, catalogs = env
    return asyncio.run(routed.rebuild(g, store, catalogs[provider.provider_id], provider,
                                      "embedding", "a"*64, context, True))


def search(env, provider, context=2048):
    _, store, g, catalogs = env
    return asyncio.run(routed.hybrid(g, store, catalogs[provider.provider_id], provider,
                                    "embedding", "a"*64, context, "unmatched", 10, True))


def test_provider_context_and_dimension_isolation(env):
    memory, store, g, _ = env
    row = memory.add("Canonical memory")
    ollama = Provider("ollama", g)
    localai = Provider("localai", g)
    first = rebuild(env, ollama)
    assert first["indexed"] == 1
    assert search(env, ollama)["items"][0]["id"] == row["id"]
    assert search(env, localai)["cached_candidates"] == 0
    assert search(env, ollama, 4096)["cached_candidates"] == 0
    localai.dimensions = 3
    second = rebuild(env, localai)
    assert first["space"] != second["space"]
    assert search(env, localai)["cached_candidates"] == 1
    localai.dimensions = 2
    assert search(env, localai)["cached_candidates"] == 0
    assert search(env, ollama)["cached_candidates"] == 1


def test_invalidation_and_explicit_clear(env):
    memory, store, g, _ = env
    a = memory.add("First")
    b = memory.add("Second")
    c = memory.add("Third")
    ollama = Provider("ollama", g)
    localai = Provider("localai", g)
    rebuild(env, ollama)
    rebuild(env, localai)
    with closing(store.connect()) as db:
        assert db.execute("SELECT count(*) FROM routed_memory_vectors").fetchone()[0] == 6
    store.change_content(g, a["id"], "Updated", store.get(g, a["id"])["digest"], 0, "reviewed", True)
    store.classify(g, b["id"], "archived", False, None, 0, True)
    assert memory.delete(c["id"])
    with closing(store.connect()) as db:
        assert db.execute("SELECT count(*) FROM routed_memory_vectors").fetchone()[0] == 0
    rebuild(env, ollama)
    assert store.clear_index(g, True)["removed"] == 1
    assert store.get(g, a["id"])["content"] == "Updated"


def test_revocation_preserves_previous_index(env):
    memory, store, g, _ = env
    memory.add("Canonical note")
    provider = Provider("ollama", g)
    rebuild(env, provider)
    provider.revoke = True
    with pytest.raises(PermissionError):
        rebuild(env, provider)
    with closing(store.connect()) as db:
        assert db.execute("SELECT count(*) FROM routed_memory_vectors").fetchone()[0] == 1
    assert len(memory.export()) == 1


def test_space_limit_and_no_automatic_eviction(env):
    memory,store,g,_=env
    memory.add("Canonical")
    provider=Provider("ollama",g)
    for context in (512,1024,2048,4096):
        rebuild(env,provider,context)
    with pytest.raises(ValueError,match="Vector space limit"):
        rebuild(env,Provider("localai",g),2048)
    with closing(store.connect()) as db:
        assert db.execute("SELECT count(DISTINCT space) FROM routed_memory_vectors").fetchone()[0]==4
    assert len(memory.export())==1


def test_rebuild_discards_changed_memory_before_next_transmission(env):
    memory,store,g,_=env
    memory.add("First")
    memory.add("Second")
    class MutatingProvider(Provider):
        calls=0
        async def embed(self,name,value,context):
            self.calls+=1
            memory.add("New")
            return [1.0,1.0]
    provider=MutatingProvider("ollama",g)
    with pytest.raises(ValueError,match="Memory changed"):
        rebuild(env,provider)
    assert provider.calls==1
    with closing(store.connect()) as db:
        assert db.execute("SELECT count(*) FROM routed_memory_vectors").fetchone()[0]==0


def test_routed_rebuild_respects_interactive_priority(env):
    from nexus import intelligence
    from threading import Event
    from uuid import uuid4
    memory,store,g,_=env
    memory.add("Canonical")
    request=uuid4()
    intelligence.active_generations[request]=Event()
    try:
        with pytest.raises(RuntimeError,match="Local inference busy"):
            rebuild(env,Provider("ollama",g))
        assert not routed.generation.locked()
    finally:
        intelligence.active_generations.pop(request,None)
