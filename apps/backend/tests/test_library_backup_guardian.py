import pytest
from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_backup_guardian as gate

def guardian(tmp_path, allowed=True):
    actions = {"guardian.stop", "guardian.resume"}
    if allowed:
        actions.add(gate.BACKUP)
    return RuntimeGuardian(tmp_path / "guardian.sqlite", Policy(allowed=frozenset(actions)))

def run(g, tmp_path, cancelled=lambda: False):
    gate.guarded_backup(g, tmp_path / "source.db", tmp_path / "copy.db", cancelled=cancelled)

def test_allowed(tmp_path, monkeypatch):
    g = guardian(tmp_path)
    calls = []
    def snapshot(source, destination, *, cancelled, publication):
        assert not cancelled()
        with publication():
            calls.append(destination)
    monkeypatch.setattr(gate, "snapshot_catalog", snapshot)
    run(g, tmp_path)
    assert calls == [tmp_path / "copy.db"]

def test_denied(tmp_path, monkeypatch):
    g = guardian(tmp_path, False)
    monkeypatch.setattr(gate, "snapshot_catalog", lambda *a, **kw: pytest.fail("Unauthorized backup"))
    with pytest.raises(PermissionError):
        run(g, tmp_path)

@pytest.mark.parametrize("resume", [False, True])
def test_revocation(tmp_path, monkeypatch, resume):
    g = guardian(tmp_path)
    def snapshot(*args, cancelled, publication):
        g.set_stopped(True)
        if resume:
            g.set_stopped(False)
        assert cancelled()
        with publication():
            pytest.fail("Unauthorized publication")
    monkeypatch.setattr(gate, "snapshot_catalog", snapshot)
    with pytest.raises(PermissionError):
        run(g, tmp_path)

def test_external_cancel(tmp_path, monkeypatch):
    g = guardian(tmp_path)
    def snapshot(*args, cancelled, publication):
        assert cancelled()
        raise PermissionError("Cancelled")
    monkeypatch.setattr(gate, "snapshot_catalog", snapshot)
    with pytest.raises(PermissionError):
        run(g, tmp_path, lambda: True)
