import sqlite3
import pytest
from nexus.learning import LearningStore
from nexus.memory import MemoryStore

def test_learning(tmp_path):
    path = tmp_path/"learning.db"
    sqlite3.connect(path).close()
    memory = MemoryStore(path)
    memory.initialize()
    old = memory.add("existing knowledge")
    store = LearningStore(path)
    item = store.propose("correction","new knowledge","user feedback",0.8)
    assert memory.search("new knowledge")==[]
    store = LearningStore(path)
    assert store.get(item["id"])["state"]=="pending"
    store.review(item["id"],"approved","confirmed")
    assert memory.search("new knowledge")[0]["source"]=="learning:"+item["id"]
    assert memory.search("existing knowledge")[0]["id"]==old["id"]
    with pytest.raises(ValueError):
        store.review(item["id"],"approved","again")
    rejected=store.propose("feedback","rejected content","user",0.5)
    store.review(rejected["id"],"rejected","not verified")
    assert memory.search("rejected content")==[]

    assert any(m["id"]==old["id"] for m in store.related("existing knowledge is incorrect"))
    assert store.related("xyzzy")==[]
