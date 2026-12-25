"""Session-authorized, low-priority refresh of the existing vector cache."""
import asyncio
import logging

from nexus.knowledge_index import ACTIONS

logger = logging.getLogger(__name__)


class IndexScheduler:
    def __init__(self, guardian, refresh, busy, foreground, *, enabled=True,
                 interval=60, idle_interval=300, poll=0.1):
        self.guardian = guardian
        self.refresh = refresh
        self.busy = busy
        self.foreground = foreground
        self.enabled = enabled
        self.interval = interval
        self.idle_interval = idle_interval
        self.poll = poll
        self.task = None
        self.epoch = None
        self.scope = None
        self.report = None
        self.closed = False
        self.lock = asyncio.Lock()

    def _check(self, epoch):
        g = self.guardian
        with g.lock:
            if self.closed or g.epoch != epoch or g.status()["stopped"]:
                raise PermissionError("Index schedule revoked")
            if any(g.policy.evaluate(action) != "allow" for action in ACTIONS):
                raise PermissionError("Index policy revoked")

    def status(self):
        return {"available": self.enabled and not self.closed,
                "active": self.task is not None and not self.task.done(),
                "report": self.report, "session_only": True,
                "batch_size": 1, "scope": self.scope,
                "window": None if self.scope == "chunks" else 64}

    async def start(self, config, confirmed):
        async with self.lock:
            if confirmed is not True or not self.enabled or self.closed:
                raise PermissionError("Explicit session authorization required")
            with self.guardian.lock:
                for action in ACTIONS:
                    self.guardian.require(action)
                epoch = self.guardian.epoch
                self._check(epoch)
            if self.task is not None and not self.task.done():
                raise ValueError("Pause current index schedule first")
            scope = config.get("scope", "window")
            if scope not in {"window", "chunks"}:
                raise ValueError("Invalid index scope")
            self.epoch = epoch
            self.scope = scope
            self.report = {"state": "waiting"}
            config = dict(config)
            if scope == "chunks":
                config["cursor"] = ""
            self.task = asyncio.create_task(self._run(config, epoch))
            return self.status()

    async def _one(self, config, epoch):
        pending = asyncio.create_task(self.refresh(config, epoch))
        try:
            while not pending.done():
                await asyncio.wait({pending}, timeout=self.poll)
                self._check(epoch)
                if self.foreground() and not pending.done():
                    return None
            self._check(epoch)
            return pending.result()
        finally:
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)

    async def _run(self, config, epoch):
        try:
            while True:
                self._check(epoch)
                delay = self.interval
                if self.busy():
                    self.report = {"state": "waiting_for_idle"}
                else:
                    self.report = {"state": "indexing"}
                    try:
                        result = await self._one(config, epoch)
                        if result is None:
                            self.report = {"state": "yielded_to_chat"}
                        else:
                            with self.guardian.authorized_publication(epoch, ACTIONS):
                                if config.get("scope") == "chunks":
                                    self.report = {"state": "ok", "scope": "chunks",
                                                   **{key: result[key] for key in
                                                      ("processed", "reused", "completed_memories", "done")},
                                                   "skipped_memories": result.get("skipped_memories", 0)}
                                    config["cursor"] = "" if result["done"] else result["next_cursor"]
                                    if result["done"]:
                                        delay = self.idle_interval
                                else:
                                    self.report = {"state": "ok", **{key: result[key] for key in
                                                   ("eligible", "indexed", "processed", "remaining")}}
                                    if not result["remaining"]:
                                        delay = self.idle_interval
                    except PermissionError:
                        raise
                    except (OSError, RuntimeError, ValueError, TimeoutError):
                        self.report = {"state": "unavailable"}
                        delay = self.idle_interval
                await asyncio.sleep(delay)
        except PermissionError:
            self.report = {"state": "revoked"}
        except asyncio.CancelledError:
            raise
        except Exception as error:
            # No provider response, content, or secret in the log.
            logger.warning("Index schedule failed: %s", type(error).__name__)
            self.report = {"state": "failed"}

    async def _pause(self):
        task, self.task = self.task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.epoch = None
        self.scope = None
        self.report = {"state": "paused"}
        return self.status()

    async def pause(self):
        async with self.lock:
            return await self._pause()

    async def close(self):
        async with self.lock:
            self.closed = True
            await self._pause()
