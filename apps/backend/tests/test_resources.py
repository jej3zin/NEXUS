import pytest
from nexus import resources

def test_snapshot(tmp_path):
    data=resources.snapshot(tmp_path)
    assert data["disk"]["total"]>=data["disk"]["free"]>=0
    assert "logical" in data["cpu"]

@pytest.mark.parametrize("ram",[None,{"available":0},{"available":511*1024*1024}])
def test_admission_denied(monkeypatch,tmp_path,ram):
    monkeypatch.setattr(resources,"snapshot",lambda root:{"ram":ram})
    with pytest.raises(RuntimeError):
        resources.admit(tmp_path)

def test_admission_allowed(monkeypatch,tmp_path):
    monkeypatch.setattr(resources,"snapshot",lambda root:{"ram":{"available":512*1024*1024}})
    resources.admit(tmp_path)

def test_gpu_missing(monkeypatch):
    monkeypatch.setattr(resources.Path,"is_file",lambda self:False)
    assert resources.gpu_snapshot()==[]


def test_persisted_reservation_changes_admission(monkeypatch, tmp_path):
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"available": 1024**3}})
    resources.admit(tmp_path)
    resources.set_reserve_mib(tmp_path, 2048)
    assert resources.reserve_mib(tmp_path) == 2048
    assert (tmp_path / "resource-reserve").stat().st_mode & 0o777 == 0o600
    with pytest.raises(RuntimeError, match="Insufficient"):
        resources.admit(tmp_path)
    with pytest.raises(ValueError):
        resources.set_reserve_mib(tmp_path, 511)
    assert resources.reserve_mib(tmp_path) == 2048
