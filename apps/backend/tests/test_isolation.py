from nexus import isolation

def test_missing_sandbox(monkeypatch):
    monkeypatch.setattr(isolation.shutil, "which", lambda *a, **k: None)
    assert isolation.isolated_probe() is False
