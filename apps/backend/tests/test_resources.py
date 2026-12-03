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


def test_monitor_reuses_gpu_sample_until_expiry(monkeypatch):
    from nexus import resources_api
    clock = [10.0]
    probes = []
    monkeypatch.setattr(resources_api, "monotonic", lambda: clock[0])
    monkeypatch.setattr(resources_api, "_gpu_expires", 0.0)
    monkeypatch.setattr(resources_api, "_gpu_devices", [])
    monkeypatch.setattr(resources_api, "gpu_snapshot", lambda: probes.append(True) or [])
    resources_api.recent_gpu_devices()
    clock[0] += 4.9
    resources_api.recent_gpu_devices()
    assert len(probes) == 1
    clock[0] += 0.2
    resources_api.recent_gpu_devices()
    assert len(probes) == 2


def test_resource_read_revoked_during_gpu_probe(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    from nexus import resources_api
    from nexus.guardian import RuntimeGuardian, Policy
    db = tmp_path / "nexus.db"
    guardian = RuntimeGuardian(db, Policy(allowed=frozenset({"resources.read", "guardian.stop"})))
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(db=db, core=SimpleNamespace(guardian=guardian))))
    monkeypatch.setattr(resources_api, "recent_gpu_devices", lambda: guardian.set_stopped(True) or [])
    with pytest.raises(HTTPException) as denied:
        resources_api.status(request)
    assert denied.value.status_code == 403


@pytest.mark.parametrize("line", ["GPU, 0, 0, 10", "GPU, 100, -1, 20", "GPU, 100, 101, 20", "GPU, 100, 50, 101", "GPU, 100, 50, -1", ", 100, 50, 10"])
def test_invalid_gpu_telemetry_is_unavailable(monkeypatch, line):
    from types import SimpleNamespace
    monkeypatch.setattr(resources.Path, "is_file", lambda self: True)
    monkeypatch.setattr(resources.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(stdout=line))
    assert resources.gpu_snapshot() == []


def test_valid_gpu_telemetry_preserves_capacity(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(resources.Path, "is_file", lambda self: True)
    monkeypatch.setattr(resources.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(stdout="GPU, 4096, 512, 100"))
    assert resources.gpu_snapshot() == [{"name":"GPU", "total_mib":4096, "used_mib":512, "utilization":100}]
