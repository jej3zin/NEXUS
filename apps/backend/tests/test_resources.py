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


def test_memory_snapshot_valid_and_zero_swap(tmp_path):
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal: 1024 kB\nMemAvailable: 512 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\nHugePages_Total: 0\n")
    ram, swap = resources.memory_snapshot(meminfo)
    assert ram == {"total": 1024 * 1024, "available": 512 * 1024}
    assert swap == {"total": 0, "free": 0}


@pytest.mark.parametrize("swap_fields", ["SwapTotal: 10 kB\nSwapFree: 11 kB", "SwapTotal: -1 kB\nSwapFree: 0 kB", "SwapTotal: invalid kB\nSwapFree: 0 kB", "SwapTotal: 10 MB\nSwapFree: 0 kB", "SwapTotal: 10 kB\nSwapTotal: 20 kB\nSwapFree: 0 kB", "SwapTotal: 10 kB"])
def test_invalid_swap_does_not_hide_valid_ram(tmp_path, swap_fields):
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal: 1024 kB\nMemAvailable: 512 kB\n" + swap_fields)
    ram, swap = resources.memory_snapshot(meminfo)
    assert ram["available"] == 512 * 1024
    assert swap is None


def test_missing_memory_snapshot(tmp_path):
    assert resources.memory_snapshot(tmp_path / "missing") == (None, None)


def test_invalid_ram_does_not_hide_valid_swap(tmp_path):
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal: 100 kB\nMemAvailable: 101 kB\nSwapTotal: 10 kB\nSwapFree: 2 kB\n")
    ram, swap = resources.memory_snapshot(meminfo)
    assert ram is None
    assert swap == {"total": 10240, "free": 2048}


def test_snapshot_distinguishes_configured_temp_from_system_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    seen = []
    monkeypatch.setattr(resources, "filesystem_snapshot", lambda root: seen.append(root) or {"free": 1})
    result = resources.snapshot(tmp_path)
    assert seen == [str(tmp_path), "/tmp"]
    assert result["temporary_disk"] == result["system_tmp"] == {"free": 1}


def test_filesystem_snapshot_missing_is_unknown(tmp_path):
    assert resources.filesystem_snapshot(tmp_path / "missing") is None


def test_filesystem_snapshot_reports_capacity(tmp_path):
    data = resources.filesystem_snapshot(tmp_path)
    assert 0 <= data["free"] <= data["total"]
    assert data["inodes_free"] is None or 0 <= data["inodes_free"] <= data["inodes_total"]


@pytest.fixture
def cgroup_tree(tmp_path):
    root = tmp_path / "cgroup"
    leaf = root / "user.slice" / "nexus.scope"
    leaf.mkdir(parents=True)
    membership = tmp_path / "membership"
    membership.write_text("0::/user.slice/nexus.scope\n")
    return membership, root, leaf


def test_cgroup_memory_accounts_for_shared_ancestor_usage(cgroup_tree):
    membership, root, leaf = cgroup_tree
    (leaf / "memory.max").write_text("1000")
    (leaf / "memory.current").write_text("200")
    (leaf.parent / "memory.max").write_text("2000")
    (leaf.parent / "memory.current").write_text("1900")
    result = resources.cgroup_memory(membership, root)
    assert result == {"status": "limited", "limit": 1000, "available": 100}
    assert resources.effective_memory({"total": 4000, "available": 3000}, result) == {"total": 1000, "available": 100}


def test_cgroup_memory_unlimited_child_still_inherits_limit(cgroup_tree):
    membership, root, leaf = cgroup_tree
    (leaf / "memory.max").write_text("max")
    (root / "memory.max").write_text("4096")
    (root / "memory.current").write_text("8192")
    assert resources.cgroup_memory(membership, root) == {"status":"limited","limit":4096,"available":0}


@pytest.mark.parametrize("maximum,current", [("invalid","0"), ("1000","-1"), ("1000",None)])
def test_invalid_cgroup_limits_are_unknown(cgroup_tree, maximum, current):
    membership, root, leaf = cgroup_tree
    (leaf / "memory.max").write_text(maximum)
    if current is not None:
        (leaf / "memory.current").write_text(current)
    result = resources.cgroup_memory(membership, root)
    assert result["status"] == "unavailable"
    assert resources.effective_memory({"total":4096,"available":4096}, result) is None


def test_cgroup_unlimited_and_legacy_membership(cgroup_tree):
    membership, root, leaf = cgroup_tree
    assert resources.cgroup_memory(membership,root)["status"] == "unlimited"
    membership.write_text("5:memory:/legacy\n")
    assert resources.cgroup_memory(membership,root)["status"] == "unsupported"


@pytest.mark.parametrize("group", ["/missing", "/../escape", "relative"])
def test_cgroup_invalid_membership_fails_closed(cgroup_tree, group):
    membership, root, leaf = cgroup_tree
    membership.write_text("0::"+group+"\n")
    assert resources.cgroup_memory(membership,root)["status"] == "unavailable"


@pytest.mark.parametrize("effective", [None, {"total": 1024**3, "available": 511*1024**2}])
def test_admission_rejects_low_or_unknown_effective_memory(tmp_path, monkeypatch, effective):
    monkeypatch.setattr(resources,"snapshot",lambda _:{"ram":{"total":8*1024**3,"available":4*1024**3},"effective_ram":effective})
    with pytest.raises(RuntimeError):
        resources.admit(tmp_path)


def test_admission_respects_effective_memory_threshold(tmp_path, monkeypatch):
    monkeypatch.setattr(resources,"snapshot",lambda _:{"ram":{"total":8*1024**3,"available":4*1024**3},"effective_ram":{"total":1024**3,"available":512*1024**2}})
    resources.admit(tmp_path)


def test_resource_policy_revoked_without_epoch_during_gpu_probe(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    from nexus import resources_api
    from nexus.guardian import RuntimeGuardian, Policy
    db = tmp_path / "nexus.db"
    guardian = RuntimeGuardian(db, Policy(allowed=frozenset({"resources.read"})))
    epoch = guardian.epoch
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(db=db, core=SimpleNamespace(guardian=guardian))))
    monkeypatch.setattr(resources_api, "snapshot", lambda _: {})
    monkeypatch.setattr(resources_api, "npu_count", lambda: 0)
    def revoke():
        with guardian.lock:
            guardian.policy = Policy(allowed=frozenset())
        assert guardian.epoch == epoch
        return []
    monkeypatch.setattr(resources_api, "recent_gpu_devices", revoke)
    with pytest.raises(HTTPException) as denied:
        resources_api.status(request)
    assert denied.value.status_code == 403
    assert guardian.audit(action="resources.read")[0]["decision"] == "deny"
