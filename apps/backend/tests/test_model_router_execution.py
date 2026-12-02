import asyncio
from types import SimpleNamespace
from threading import RLock

import pytest
from nexus import model_router_execution as execution


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.denied = set()

    def require(self, action):
        if action in self.denied:
            raise PermissionError(action)


def profile(name, digest, quality):
    return dict(name=name, digest=digest, tasks=["planning"], context_tokens=4096,
                quantization="Q4", device="cpu", ram_mib=512, vram_mib=0,
                quality=quality, latency=4)


@pytest.fixture
def environment(monkeypatch):
    g = Guardian()
    profiles = [profile("small", "a"*64, 2), profile("best", "b"*64, 5)]
    installed = [dict(name=p["name"], digest=p["digest"]) for p in profiles]
    async def discover(self):
        return installed
    monkeypatch.setattr(execution.OllamaCatalog, "installed", discover)
    monkeypatch.setattr(execution, "snapshot", lambda root: {"ram": {"available": 4096*1024**2}})
    monkeypatch.setattr(execution, "gpu_snapshot", lambda: [])
    catalog = SimpleNamespace(list=lambda guardian: [{"profile": p} for p in profiles])
    def select(pinned=None):
        return asyncio.run(execution.planning_selection(g, catalog, None, 0, "agents.run", pinned))
    return g, installed, select


def test_select_and_pin(environment):
    g, installed, select = environment
    assert select()["identity"] == "best@" + "b"*64
    assert select("small@" + "a"*64)["profile"]["name"] == "small"
    installed.pop()
    assert select()["profile"]["name"] == "small"
    with pytest.raises(ValueError):
        select("best@" + "b"*64)


def test_permission_and_epoch(environment):
    g, _, select = environment
    g.denied.add("resources.read")
    with pytest.raises(PermissionError):
        select()
    g.denied.clear()
    g.epoch += 1
    with pytest.raises(PermissionError):
        select()


def test_epoch_changed_during_discovery(environment, monkeypatch):
    g, installed, select = environment
    async def discover(self):
        g.epoch += 1
        return installed
    monkeypatch.setattr(execution.OllamaCatalog, "installed", discover)
    with pytest.raises(PermissionError):
        select()


def test_no_model_when_memory_insufficient(environment, monkeypatch):
    _, _, select = environment
    monkeypatch.setattr(execution, "snapshot", lambda root: {"ram": {"available": 512*1024**2}})
    with pytest.raises(ValueError):
        select()
