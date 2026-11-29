import pytest
from nexus.developer import DeveloperStore

def test_review_lifecycle(tmp_path):
    path = tmp_path / "developer.db"
    path.touch()
    store = DeveloperStore(path)
    key = store.create("review", "Review", "Local change")
    store.change(key, "open", "")
    with pytest.raises(ValueError):
        store.change(key, "approve", "", False)
    store.change(key, "request_changes", "Fix tests")
    store.change(key, "reopen", "")
    store.change(key, "approve", "", True)
    reopened = DeveloperStore(path)
    assert reopened.list()[0]["state"] == "approved"
    assert len(reopened.history(key)) == 5
