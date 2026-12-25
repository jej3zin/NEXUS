import asyncio
from contextlib import contextmanager
from threading import RLock

import pytest

from nexus.knowledge_index_scheduler import IndexScheduler


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.stopped = False
        self.denied = set()
        self.policy = self

    def status(self):
        return {"stopped": self.stopped}

    def evaluate(self, action):
        return "deny" if action in self.denied else "allow"

    def require(self, action):
        if self.stopped or self.evaluate(action) != "allow":
            raise PermissionError(action)

    @contextmanager
    def authorized_publication(self, epoch, actions):
        with self.lock:
            if epoch != self.epoch:
                raise PermissionError("revoked")
            for action in actions:
                self.require(action)
            yield


async def until(predicate):
    async with asyncio.timeout(2):
        while not predicate():
            await asyncio.sleep(0.001)


def make(**kwargs):
    g = Guardian()
    flags = {"busy": False, "foreground": False}
    calls = []
    async def refresh(config, epoch):
        calls.append((config, epoch))
        return {"eligible": 2, "indexed": min(len(calls), 2),
                "processed": 1 if len(calls) <= 2 else 0,
                "remaining": max(2 - len(calls), 0)}
    scheduler = IndexScheduler(g, kwargs.pop("refresh", refresh), lambda: flags["busy"],
                               lambda: flags["foreground"], interval=0.01,
                               idle_interval=0.2, poll=0.001, **kwargs)
    return scheduler, g, flags, calls


def test_idle_batches_and_pause():
    async def scenario():
        s, g, flags, calls = make()
        flags["busy"] = True
        await s.start({"model": "local"}, True)
        try:
            await until(lambda: s.report["state"] == "waiting_for_idle")
            assert calls == []
            flags["busy"] = False
            await until(lambda: s.report.get("remaining") == 0)
            assert len(calls) == 2
            assert calls[0][1] == g.epoch
            with pytest.raises(ValueError):
                await s.start({}, True)
            await s.pause()
            assert not s.status()["active"]
            await asyncio.sleep(0.03)
            assert len(calls) == 2
        finally:
            await s.close()
    asyncio.run(scenario())


def test_foreground_cancels_work():
    async def scenario():
        entered, cancelled = asyncio.Event(), asyncio.Event()
        async def slow(config, epoch):
            entered.set()
            try:
                await asyncio.Future()
            finally:
                cancelled.set()
        s, _, flags, _ = make(refresh=slow)
        await s.start({}, True)
        try:
            await entered.wait()
            flags["foreground"] = flags["busy"] = True
            await until(cancelled.is_set)
            assert s.status()["active"]
        finally:
            await s.close()
    asyncio.run(scenario())


def test_revocation_cancels_work():
    async def scenario():
        entered, cancelled = asyncio.Event(), asyncio.Event()
        async def slow(config, epoch):
            entered.set()
            try:
                await asyncio.Future()
            finally:
                cancelled.set()
        s, g, _, _ = make(refresh=slow)
        await s.start({}, True)
        try:
            await entered.wait()
            g.epoch += 1
            await until(lambda: not s.status()["active"])
            assert cancelled.is_set() and s.report == {"state": "revoked"}
        finally:
            await s.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("enabled,confirmed", [(False, True), (True, False), (True, 1)])
def test_explicit_authorization(enabled, confirmed):
    async def scenario():
        s, _, _, calls = make(enabled=enabled)
        with pytest.raises(PermissionError):
            await s.start({}, confirmed)
        assert calls == []
        await s.close()
    asyncio.run(scenario())


def test_policy_denial():
    async def scenario():
        s, g, _, _ = make()
        g.denied.add("models.embed")
        with pytest.raises(PermissionError):
            await s.start({}, True)
        await s.close()
    asyncio.run(scenario())


def test_restart_has_no_implicit_authority():
    async def scenario():
        first, _, _, _ = make()
        await first.start({}, True)
        await first.close()
        second, _, _, calls = make()
        assert not second.status()["active"] and calls == []
        await second.close()
    asyncio.run(scenario())


def test_unavailable_backoff_and_recovery():
    async def scenario():
        calls = []
        async def refresh(config, epoch):
            calls.append(epoch)
            if len(calls) == 1:
                raise RuntimeError("busy")
            return {"eligible": 1, "indexed": 1, "processed": 1, "remaining": 0}
        s, _, _, _ = make(refresh=refresh)
        await s.start({}, True)
        try:
            await until(lambda: s.report["state"] == "unavailable")
            await asyncio.sleep(0.02)
            assert len(calls) == 1
            await until(lambda: s.report["state"] == "ok")
            assert len(calls) == 2
        finally:
            await s.close()
    asyncio.run(scenario())
