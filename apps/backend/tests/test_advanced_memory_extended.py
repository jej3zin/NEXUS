import asyncio
import json
import sqlite3
from pathlib import Path
import httpx
import pytest
from nexus.advanced_memory import AdvancedMemory
from nexus.guardian import Policy, RuntimeGuardian
from nexus.memory import MemoryStore
from nexus import memory_vectors as vectors, memory_vault as vault

@pytest.fixture
def setup(tmp_path):
    path=tmp_path/"memory.db"
    memory=MemoryStore(path)
    memory.initialize()
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({"memory.read","memory.write","memory.delete","models.read","chat.generate","guardian.stop","guardian.resume"})))
    return memory,AdvancedMemory(path),guardian

def count(store,table):
    with sqlite3.connect(store.path) as db:
        return db.execute("SELECT count(*) FROM "+table).fetchone()[0]

def test_revision_history_and_cleanup(setup):
    memory,store,g=setup
    row=store.get(g,memory.add("Original")["id"])
    changed=store.change_content(g,row["id"],"Revision",row["digest"],0,"Review",True)
    assert changed["revision"]==1
    assert store.history(g,row["id"])[0]["content"]=="Original"
    with pytest.raises(ValueError):
        store.change_content(g,row["id"],"Stale",row["digest"],0,"Review",True)
    assert store.delete(g,row["id"],changed["digest"],1,True)["deleted"]
    assert count(store,"memory_history")==0

def test_protected_legacy_delete_and_revision(setup):
    memory,store,g=setup
    for source,pinned in [("learning:approved",False),("user",True)]:
        row=store.get(g,memory.add("Protected",source)["id"])
        if pinned:
            row=store.classify(g,row["id"],"personal",True,None,0,True)
        with pytest.raises(PermissionError):
            memory.delete(row["id"])
        with pytest.raises(PermissionError):
            store.change_content(g,row["id"],"Replace",row["digest"],row["revision"],"Review",True)
        assert store.get(g,row["id"])["content"]=="Protected"

def test_consolidation_and_archive_legacy_retrieval(setup):
    memory,store,g=setup
    a,b=[store.get(g,memory.add("Exact duplicate")["id"]) for _ in range(2)]
    store.consolidate(g,a["id"],b["id"],b["digest"],0,"Same bytes",True)
    assert [r["id"] for r in memory.search("duplicate")]==[a["id"]]
    assert [r["id"] for r in memory.search_terms("duplicate")]==[a["id"]]
    assert len(memory.export())==2 and len(memory.export(active_only=True))==1
    assert store.get(g,b["id"])["layer"]=="archived"
    assert store.graph(g,b["id"])["edges"][0]["relation"]=="duplicates"

def test_shared_entities_expand_and_unlink(setup):
    memory,store,g=setup
    a,b=[memory.add(t)["id"] for t in ("Alpha","Other")]
    for ident in (a,b):
        store.entity(g,ident,"NEXUS","Reviewed",True)
    assert [r["id"] for r in store.search(g,"Alpha")["items"]]==[a,b]
    store.entity(g,b,"nexus","Reviewed",True,True)
    assert [r["id"] for r in store.search(g,"Alpha")["items"]]==[a]
    store.link(g,a,b,"relates","Reviewed",True)
    store.unlink(g,a,b,"relates",True)
    assert store.graph(g,a)["edges"]==[]

def test_vault_import_conflicts_and_deletion_gate(setup):
    memory,store,g=setup
    row=store.get(g,memory.add("Original")["id"])
    ident,base=row["id"],row["digest"]
    exported=vault.export_note(g,store,ident,base,True)
    path=Path(exported["directory"])/exported["filename"]
    header="# Memory "+ident+"\n\n"
    path.write_text(header+"External edit")
    with pytest.raises(ValueError):
        vault.export_note(g,store,ident,base,True)
    preview=vault.preview(g,store,ident,base)
    assert preview["status"]=="import_available"
    path.write_text(header+"Different edit")
    with pytest.raises(ValueError):
        vault.import_note(g,store,ident,base,preview["note_digest"],0,"Review",True)
    preview=vault.preview(g,store,ident,base)
    changed=vault.import_note(g,store,ident,base,preview["note_digest"],0,"Review",True)
    assert changed["content"]=="Different edit" and changed["revision"]==1
    assert store.history(g,ident)[0]["content"]=="Original"
    path.write_text(header+"Another external edit")
    assert vault.preview(g,store,ident,base)["status"]=="conflict"
    with pytest.raises(PermissionError):
        memory.delete(ident)
    with pytest.raises(ValueError):
        vault.acknowledge_removed(g,store,ident,base,True)
    path.unlink()
    vault.acknowledge_removed(g,store,ident,base,True)
    assert store.delete(g,ident,changed["digest"],1,True)["deleted"]

def test_vault_refuses_symlink(setup,tmp_path):
    memory,store,g=setup
    row=store.get(g,memory.add("Original")["id"])
    elsewhere=tmp_path/"elsewhere"
    elsewhere.mkdir()
    (tmp_path/"Vault").symlink_to(elsewhere,target_is_directory=True)
    with pytest.raises(OSError):
        vault.export_note(g,store,row["id"],row["digest"],True)
    assert list(elsewhere.iterdir())==[]

def test_vault_legacy_note_blocks_deletion(setup):
    memory,store,g=setup
    row=store.get(g,memory.add("Original")["id"])
    memory.sync_markdown(memory.path.parent/"Vault")
    with pytest.raises(ValueError):
        store.delete(g,row["id"],row["digest"],0,True)

@pytest.mark.parametrize("value",[[0,0],[True,1],[float("nan"),1],[],[1]*2049])
def test_invalid_embedding(value):
    with pytest.raises(ValueError):
        vectors.normalized(value)

@pytest.mark.parametrize("mode",["normal","revoked","changed"])
def test_local_vector_rebuild_and_invalidation(setup,monkeypatch,mode):
    memory,store,g=setup
    a=store.get(g,memory.add("Alpha")["id"])
    b=store.get(g,memory.add("Beta")["id"])
    calls=[]
    def handler(request):
        calls.append(request.url.path)
        assert request.url.host=="127.0.0.1"
        if request.url.path=="/api/show":
            return httpx.Response(200,json={})
        if request.url.path=="/api/tags":
            return httpx.Response(200,json={"models":[{"name":"local","digest":"a"*64}]})
        payload=json.loads(request.content)
        if mode=="revoked":
            g.set_stopped(True)
            g.set_stopped(False)
        if mode=="changed":
            memory.add("New record")
        values=[[1,0] if s=="Alpha" or s=="Query" else [0,1] for s in payload["input"]]
        return httpx.Response(200,json={"embeddings":values})
    monkeypatch.setattr(vectors,"admit",lambda _:None)
    monkeypatch.setattr(vectors,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    with pytest.raises(PermissionError):
        asyncio.run(vectors.rebuild(g,store,"local",False))
    assert not calls
    if mode!="normal":
        with pytest.raises(PermissionError if mode=="revoked" else ValueError):
            asyncio.run(vectors.rebuild(g,store,"local",True))
        assert count(store,"memory_vectors")==0
        return
    assert asyncio.run(vectors.rebuild(g,store,"local",True))["indexed"]==2
    result=asyncio.run(vectors.hybrid(g,store,"Query","local",20,True))
    assert result["items"][0]["id"]==a["id"]
    store.change_content(g,a["id"],"Changed",a["digest"],0,"Review",True)
    assert count(store,"memory_vectors")==1
    store.classify(g,b["id"],"archived",False,None,0,True)
    assert count(store,"memory_vectors")==0


def test_usage_defers_retention_without_deleting(setup):
    memory,store,g=setup
    row=store.get(g,memory.add("Useful memory")["id"])
    store.classify(g,row["id"],"operational",False,"2000-01-01",0,True)
    assert len(store.review_candidates(g))==1
    with pytest.raises(PermissionError):
        store.mark_used(g,row["id"],False)
    assert store.mark_used(g,row["id"],True)["uses"]==1
    assert store.review_candidates(g)==[]
    assert store.mark_used(g,row["id"],True)["uses"]==2
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE memory_usage SET last_used='2000-01-01T00:00:00+00:00'")
    assert len(store.review_candidates(g))==1
    assert memory.delete(row["id"])
    assert count(store,"memory_usage")==0


def test_agent_context_is_bounded_and_filters_archive(setup):
    from nexus.agent_tools import dispatch
    memory,store,_=setup
    g=RuntimeGuardian(store.path,Policy(allowed=frozenset({"agents.run","memory.read","memory.write"})))
    a=memory.add("Alpha "+"x"*800)
    b=memory.add("Related context")
    c=memory.add("Archived context")
    store.link(g,a["id"],b["id"],"relates","Reviewed",True)
    store.link(g,a["id"],c["id"],"relates","Reviewed",True)
    store.classify(g,c["id"],"archived",False,None,0,True)
    result=dispatch("memory_search",{"query":"Alpha"},memory,g,advanced=store)
    assert [row["id"] for row in result]==[a["id"],b["id"]]
    assert len(result[0]["content"])==500 and result[0]["truncated"]
    assert result[1]["related"] and not result[1]["verified"]


def test_additive_upgrade_preserves_existing_rows(tmp_path):
    path=tmp_path/"old.db"
    memory=MemoryStore(path)
    memory.initialize()
    original=memory.add("Legacy content")
    g=RuntimeGuardian(path,Policy(allowed=frozenset({"memory.read","memory.write"})))
    store=AdvancedMemory(path)
    assert store.get(g,original["id"])["content"]=="Legacy content"
    assert memory.export()==[original]
    store.classify(g,original["id"],"semantic",False,None,0,True)
    assert AdvancedMemory(path).get(g,original["id"])["revision"]==1
    assert memory.export()==[original]


@pytest.mark.parametrize("operation", ["semantic", "rebuild"])
@pytest.mark.parametrize("change", ["remote", "digest", "memory", "permission"])
def test_embedding_stops_before_next_batch(setup, monkeypatch, operation, change):
    from nexus.semantic import semantic_search

    memory, store, g = setup
    for i in range(9):
        memory.add(f"Local memory {i}")
    batches = []

    def handler(request):
        if request.url.path == "/api/tags":
            digest = "b" if batches and change == "digest" else "a"
            return httpx.Response(200, json={"models": [{"name": "local", "digest": digest * 64}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"remote_model": "external"} if batches and change == "remote" else {})
        assert request.url.path == "/api/embed"
        inputs = json.loads(request.content)["input"]
        batches.append(inputs)
        if change == "memory":
            memory.add("New record")
        elif change == "permission":
            old = g.policy
            monkeypatch.setattr(g, "policy", Policy(old.allowed - {"models.read"}, old.approval_required))
        return httpx.Response(200, json={"embeddings": [[1, 0] for _ in inputs]})

    monkeypatch.setattr(vectors, "admit", lambda _: None)
    monkeypatch.setattr(vectors, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)))
    error = PermissionError if change in {"remote", "permission"} else ValueError
    with pytest.raises(error):
        if operation == "semantic":
            asyncio.run(semantic_search(memory, "query", "local", 5, g))
        else:
            asyncio.run(vectors.rebuild(g, store, "local", True))
    assert len(batches) == 1
    assert count(store, "memory_vectors") == 0
