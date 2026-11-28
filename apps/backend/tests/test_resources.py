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
