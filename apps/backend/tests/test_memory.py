import pytest
from nexus.memory import MemoryStore

def test_persistence(tmp_path):
    path = tmp_path / "memory.db"
    store = MemoryStore(path)
    store.initialize()
    item = store.add("NEXUS local memory", "user")
    reopened = MemoryStore(path)
    reopened.initialize()
    assert reopened.search("nexus") == [item]
    assert reopened.search("' OR 1=1 --") == []
    assert reopened.search("%") == []

def test_invalid_input(tmp_path):
    store = MemoryStore(tmp_path / "memory.db")
    store.initialize()
    with pytest.raises(ValueError):
        store.add(" ")
    with pytest.raises(ValueError):
        store.search("memory", 101)
