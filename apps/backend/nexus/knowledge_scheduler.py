"""Explicitly enabled, bounded offline knowledge review for a backend session."""
from threading import Event, Thread
from time import monotonic
from secrets import token_hex
import sqlite3
import logging

from nexus.guardian import Decision
from nexus.intelligence import background_busy

INTERVAL_SECONDS = 6 * 3600
PAGE_LIMIT = 50
ACTIONS = ("learning.read", "memory.read")
logger = logging.getLogger(__name__)


class KnowledgeReviewScheduler:
    def __init__(self, store, guardian, *, enabled=True, clock=monotonic):
        self.store = store
        self.guardian = guardian
        self.enabled = enabled
        self.clock = clock
        self.closed = Event()
        self.thread = Thread(target=self.run, name="knowledge-review", daemon=True)
        self.session = None
        self.epoch = None
        self.due = None
        self.report = None

    def _reset(self):
        # State is protected by the Guardian lock.
        self.session = self.epoch = self.due = self.report = None

    def _valid(self):
        return (self.enabled and not self.closed.is_set()
                and not self.guardian.status()["stopped"]
                and all(self.guardian.policy.evaluate(a) == Decision.ALLOW for a in ACTIONS))

    def start(self, confirmed):
        with self.guardian.lock:
            if confirmed is not True or not self._valid():
                raise PermissionError("Local review not authorized")
            for action in ACTIONS:
                self.guardian.require(action)
            if self.session is None or self.epoch != self.guardian.epoch:
                self._reset()
                self.session = token_hex(16)
                self.epoch = self.guardian.epoch
                self.due = self.clock()
            return self.status()

    def pause(self):
        with self.guardian.lock:
            self._reset()
            return {"active": False}

    def status(self):
        with self.guardian.lock:
            if not self._valid() or self.epoch != self.guardian.epoch:
                self._reset()
            return {"available": self.enabled, "active": self.session is not None,
                    "interval_seconds": INTERVAL_SECONDS, "report": self.report,
                    "network_used": False}

    def tick(self):
        with self.guardian.lock:
            if self.session is None:
                return
            if not self._valid() or self.epoch != self.guardian.epoch:
                self._reset()
                return
            if self.clock() < self.due or background_busy():
                return
            session, epoch = self.session, self.epoch
            try:
                for action in ACTIONS:
                    self.guardian.require(action)
            except PermissionError:
                self._reset()
                return
            self.due = self.clock() + INTERVAL_SECONDS
        # Never hold the Guardian lock during SQLite collection. Only aggregate
        # counts from one bounded page; no model inference, writes or network.
        try:
            plan = self.store.knowledge_review_plan(limit=PAGE_LIMIT)
            items = plan["items"]
            report = {"status": "ok", "checked": len(items),
                      "review_due": sum(i["review_status"] == "review_due" for i in items),
                      "unknown_date": sum(i["review_status"] == "unknown" for i in items),
                      "metadata_conflicts": len(plan["metadata_conflicts_on_page"]),
                      "partial": plan["next_offset"] is not None,
                      "generated_at": plan["generated_at"]}
        except (sqlite3.Error, OSError, ValueError):
            report = {"status": "unavailable"}
        try:
            with self.guardian.authorized_publication(epoch, ACTIONS):
                if self.session == session and not self.closed.is_set():
                    self.report = report
        except PermissionError:
            with self.guardian.lock:
                if self.session == session:
                    self._reset()

    def run(self):
        while not self.closed.wait(60):
            try:
                self.tick()
            except (sqlite3.Error, OSError, PermissionError, ValueError):
                # A failed Guardian or database observation must not leave an
                # apparently running schedule with stale review data.
                self.pause()
                logger.warning("Knowledge review schedule paused")

    def close(self):
        self.closed.set()
        self.pause()
        if self.thread.ident is not None:
            self.thread.join()
