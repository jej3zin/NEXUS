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
    store.bind_review(key, "sample", "a"*40, "b"*40)
    store.change(key, "approve", "", True)
    reopened = DeveloperStore(path)
    assert reopened.list()[0]["state"] == "approved"
    assert len(reopened.history(key)) == 6
    assert reopened.approved_review(key)["head_sha"] == "b"*40
    with pytest.raises(ValueError):
        reopened.bind_review(key, "sample", "a"*40, "c"*40)
