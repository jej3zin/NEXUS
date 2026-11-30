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


def test_fixed_git_tasks_disable_repository_hooks_and_fsmonitor():
    from nexus.developer_sandbox import GIT_PREFIX, TASKS
    assert "core.hooksPath=/dev/null" in GIT_PREFIX
    assert "core.fsmonitor=false" in GIT_PREFIX
    assert "protocol.allow=never" in GIT_PREFIX
    for name, argv in TASKS.items():
        if name.startswith("git-"):
            assert tuple(argv[:len(GIT_PREFIX)]) == GIT_PREFIX
    assert "--no-ext-diff" in TASKS["git-diff"]
    assert "--no-textconv" in TASKS["git-diff"]


def test_controller_uses_hardened_git_prefix(monkeypatch, tmp_path):
    from nexus import developer_controller
    from nexus.developer_sandbox import GIT_PREFIX
    calls = []
    def fake_run(workspace, root, argv, guardian, confirmed, **kwargs):
        calls.append((argv, confirmed, kwargs))
        return {"exit_code": 0, "log": "ok"}
    monkeypatch.setattr(developer_controller, "run_isolated", fake_run)
    assert developer_controller.git(tmp_path, tmp_path, object(), "status") == "ok"
    argv, confirmed, kwargs = calls[0]
    assert tuple(argv[:len(GIT_PREFIX)]) == GIT_PREFIX
    assert confirmed is True
    assert kwargs["write"] is False


def test_workspace_lock_is_exclusive_and_released(tmp_path):
    from nexus.developer_sandbox import workspace_lock
    root = tmp_path / "workspaces"
    root.mkdir(mode=0o700)
    with workspace_lock(root):
        with pytest.raises(RuntimeError, match="Another developer operation"):
            with workspace_lock(root):
                pytest.fail("Concurrent operation admitted")
    with workspace_lock(root):
        pass


def test_workspace_lock_rejects_symlink(tmp_path):
    from nexus.developer_sandbox import workspace_lock
    root = tmp_path / "workspaces"
    root.mkdir(mode=0o700)
    target = tmp_path / "target"
    target.write_text("untouched")
    (root / ".controller-lock").symlink_to(target)
    with pytest.raises(OSError):
        with workspace_lock(root):
            pytest.fail("Symlink lock admitted")
    assert target.read_text() == "untouched"


def test_run_task_cannot_overlap_controller(monkeypatch, tmp_path):
    from nexus import developer_sandbox
    from nexus.guardian import Policy
    root = tmp_path / "workspaces"
    root.mkdir(mode=0o700)
    workspace = root / "sample"
    workspace.mkdir()
    guardian = Policy(allowed=frozenset({"developer.execute"}))
    calls = []
    def fake_run(*args, **kwargs):
        calls.append(args)
        return {"exit_code": 0, "log": ""}
    monkeypatch.setattr(developer_sandbox, "run_isolated", fake_run)
    with developer_sandbox.workspace_lock(root):
        with pytest.raises(RuntimeError, match="Another developer operation"):
            developer_sandbox.run_task(workspace, root, "git-status", guardian, True)
    assert not calls
    assert developer_sandbox.run_task(workspace, root, "git-status", guardian, True)["exit_code"] == 0
    assert len(calls) == 1
