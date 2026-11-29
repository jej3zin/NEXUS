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


def test_restore_does_not_restore_approval(tmp_path):
    source = tmp_path / "source.db"
    target = tmp_path / "target.db"
    source.touch()
    target.touch()
    original = DeveloperStore(source)
    key = original.create("review", "Review", "Local change")
    original.bind_review(key, "sample", "a"*40, "b"*40)
    original.change(key, "open", "")
    original.change(key, "approve", "", True)
    restored = DeveloperStore(target)
    assert restored.restore(original.export()) == 1
    assert restored.list()[0]["state"] == "open"
    with pytest.raises(PermissionError):
        restored.approved_review(key)
    with pytest.raises(ValueError):
        restored.restore(original.export())


def test_sandbox_rejects_unapproved_or_outside_workspace(tmp_path):
    from nexus.developer_sandbox import run_task
    from nexus.guardian import Policy
    root = tmp_path / "workspaces"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    guardian = Policy(allowed=frozenset({"developer.execute"}))
    with pytest.raises(PermissionError):
        run_task(outside, root, "git-status", guardian, False)
    with pytest.raises(ValueError):
        run_task(outside, root, "git-status", guardian, True)
    with pytest.raises(ValueError):
        run_task(outside, root, "unknown", guardian, True)
