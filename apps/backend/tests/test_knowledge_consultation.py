from contextlib import contextmanager
import json
import sqlite3
from threading import RLock

import pytest
from nexus import knowledge_consultation as k


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.denied = set()

    @contextmanager
    def authorized_publication(self, epoch, actions):
        with self.lock:
            if epoch != self.epoch or self.denied.intersection(actions):
                raise PermissionError("revoked")
            yield


class Store:
    def __init__(self, rows=(), fail=False):
        self.rows = list(rows)
        self.fail = fail
        self.calls = []

    def search_approved_knowledge(self, query):
        self.calls.append(query)
        if self.fail:
            raise sqlite3.OperationalError("database busy")
        return self.rows


def row(ident="a", **kwargs):
    return dict(id=ident, text="Texto aprovado", source="knowledge-import:v1:jsonl:" + "a"*64,
                reviewed_at="2024-01-01T00:00:00+00:00", reported_metadata={"source_claims_verified": False},
                **kwargs)


def test_context_bounded_and_provenance():
    store = Store([row("a"), row("b"), row("c")])
    result = k.load(store, Guardian(), 0, "q"*1000)
    assert result["knowledge_status"] == "matched"
    assert [r["id"] for r in result["knowledge_excerpts"]] == ["a", "b"]
    assert result["knowledge_excerpts"][0]["reported_metadata"]["source_claims_verified"] is False
    assert result["knowledge_excerpts"][0]["review_status"] == "review_due"
    assert store.calls == ["q"*500]
    assert len(json.dumps(result, ensure_ascii=False).encode()) <= k.MAX_CONTEXT_BYTES


def test_duplicate_and_byte_limit():
    a = row()
    assert len(k.load(Store([a, a]), Guardian(), 0, "q")["knowledge_excerpts"]) == 1
    a["text"] = "ç"*5000
    assert k.load(Store([a]), Guardian(), 0, "q") == {"knowledge_status": "no_match", "knowledge_excerpts": []}


def test_database_failure_and_no_match():
    g = Guardian()
    assert k.load(Store(fail=True), g, 0, "q")["knowledge_status"] == "unavailable"
    assert k.load(Store(), g, 0, "q")["knowledge_status"] == "no_match"


@pytest.mark.parametrize("denied", ["memory.read", "learning.read"])
def test_denied_before_read(denied):
    store, g = Store([row()]), Guardian()
    g.denied.add(denied)
    with pytest.raises(PermissionError):
        k.load(store, g, 0, "q")
    assert store.calls == []


def test_stale_epoch():
    store, g = Store([row()]), Guardian()
    g.epoch += 1
    with pytest.raises(PermissionError):
        k.load(store, g, 0, "q")
    assert store.calls == []


@pytest.mark.parametrize("conversation,mode,tools", [(False, "offline", ["memory_search"]),
    (True, "private", ["memory_search"]), (True, "offline", []), (1, "offline", ["memory_search"])])
def test_scope_denied(conversation, mode, tools):
    with pytest.raises(PermissionError):
        k.require_scope(conversation=conversation, mode=mode, tools=tools)


def test_scope_allowed():
    k.require_scope(conversation=True, mode="offline", tools=["memory_search"])
