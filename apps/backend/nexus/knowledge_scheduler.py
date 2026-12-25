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
BATCH_DELAY_SECONDS = 60
ACTIONS = ("learning.read", "memory.read")
logger = logging.getLogger(__name__)


class KnowledgeReviewScheduler:
    def __init__(self, store, guardian, *, enabled=True, clock=monotonic, import_audit=None):
        self.store = store
        self.guardian = guardian
        self.enabled = enabled
        self.clock = clock
        self.import_audit = import_audit
        self.import_pending = False
        self.closed = Event()
        self.thread = Thread(target=self.run, name="knowledge-review", daemon=True)
        self.session = None
        self.epoch = None
        self.due = None
        self.report = None
        self.cursor = ""
        self.totals = None

    def _reset(self):
        # State is protected by the Guardian lock.
        self.session = self.epoch = self.due = self.report = None
        self.cursor = ""
        self.totals = None
        self.import_pending = False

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
            cursor = self.cursor
            import_pending = self.import_pending
            totals = dict(self.totals or {"checked": 0, "review_due": 0, "unknown_date": 0,
                                          "metadata_conflicts": 0, "batches": 0})
            try:
                for action in ACTIONS:
                    self.guardian.require(action)
            except PermissionError:
                self._reset()
                return
            self.due = self.clock() + INTERVAL_SECONDS
        if import_pending:
            self._finish_import_review(session, epoch)
            return
        # Never hold the Guardian lock during SQLite collection. Only aggregate
        # counts from one bounded page; no model inference, writes or network.
        # Advance only after a successful, still-authorized publication.
        try:
            plan = self.store.knowledge_review_plan(limit=PAGE_LIMIT, after_id=cursor)
            items = plan["items"]
            next_cursor = plan["next_cursor"]
            if next_cursor is not None and (not isinstance(next_cursor, str) or next_cursor <= cursor):
                raise ValueError("Review cursor did not advance")
            totals["checked"] += len(items)
            totals["review_due"] += sum(i["review_status"] == "review_due" for i in items)
            totals["unknown_date"] += sum(i["review_status"] == "unknown" for i in items)
            totals["metadata_conflicts"] += len(plan["metadata_conflicts_on_page"])
            totals["batches"] += 1
            report = {"status": "ok", **totals, "partial": next_cursor is not None,
                      "generated_at": plan["generated_at"]}
        except (sqlite3.Error, OSError, ValueError):
            report = {"status": "unavailable"}
            next_cursor = None
        try:
            with self.guardian.authorized_publication(epoch, ACTIONS):
                if self.session == session and not self.closed.is_set():
                    self.report = report
                    if report["status"] == "ok" and next_cursor is not None:
                        self.cursor, self.totals = next_cursor, totals
                        self.due = self.clock() + BATCH_DELAY_SECONDS
                    elif report["status"] == "ok" and self.import_audit is not None:
                        self.cursor, self.totals = "", None
                        self.import_pending = True
                        self.report["import_review"] = {"status": "pending"}
                        self.due = self.clock() + BATCH_DELAY_SECONDS
                    else:
                        self.cursor, self.totals = "", None
                        self.due = self.clock() + INTERVAL_SECONDS
        except PermissionError:
            with self.guardian.lock:
                if self.session == session:
                    self._reset()

    def _finish_import_review(self, session, epoch):
        # The next tick has separately checked idleness and permissions.
        # Collect without the Guardian lock; publish only for the same session.
        try:
            result = self.import_audit(self.store)
        except (sqlite3.Error, OSError, ValueError, TimeoutError):
            result = {"status": "unavailable"}
        try:
            with self.guardian.authorized_publication(epoch, ACTIONS):
                if self.session == session and self.import_pending and not self.closed.is_set():
                    self.report = {**self.report, "import_review": result}
                    self.import_pending = False
                    self.due = self.clock() + INTERVAL_SECONDS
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
