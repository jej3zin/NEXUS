"""Bounded, local-only operational observation for the running Foundation backend."""
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median
from threading import Event, Lock, Thread
from time import monotonic, time
from secrets import token_hex
from contextlib import contextmanager
import logging
import os
import sqlite3

from nexus.guardian import Decision
from nexus.maintenance_check import database_report
from nexus.resources import admission_ram, snapshot
from nexus import operational_history, operational_processes
from nexus.operational_investigation import investigate
from nexus.operational_reproduction import replay_active

logger = logging.getLogger(__name__)
MIB = 1024 ** 2
INTERVAL = 60
MAX_GAP = 150
HISTORY = 120
WARMUP = 5
TREND_SECONDS = 3600
PERSISTENCE = 3


@dataclass(frozen=True)
class Sample:
    at: float
    pid: int
    start_ticks: int
    rss_bytes: int
    fds: int
    host_ram_available: int | None
    effective_ram_available: int | None
    host_swap_used: int | None
    disk_free: int
    tmp_free: int | None
    gpu_used_mib: int | None
    database: str
    backend_tree_rss_bytes: int | None = None
    backend_tree_fds: int | None = None
    backend_tree_processes: int | None = None
    desktop_tree_rss_bytes: int | None = None
    desktop_tree_fds: int | None = None
    desktop_tree_processes: int | None = None
    desktop_state: str = "not_managed"


def process_metrics(proc=Path("/proc/self")):
    """Only the current backend; no process discovery or arbitrary PID access."""
    stat = (proc / "stat").read_text().rsplit(")", 1)[1].split()
    start = int(stat[19])
    row = next(line for line in (proc / "status").read_text().splitlines()
               if line.startswith("VmRSS:"))
    fields = row.split()
    if len(fields) != 3 or fields[2] != "kB":
        raise ValueError("Invalid process memory")
    rss = int(fields[1]) * 1024
    fds = len(list((proc / "fd").iterdir()))
    if start < 0 or rss < 0:
        raise ValueError("Invalid process metrics")
    return start, rss, fds


def collect(path, gpu, now=monotonic):
    data = snapshot(path.parent)
    start, rss, fds = process_metrics()
    ram, effective, swap = data["ram"], admission_ram(data), data["swap"]
    tmp = data["system_tmp"]
    devices = gpu()
    check = database_report(path)
    if "needs_review" in (check["status"], check["schema"]):
        database = "needs_review"
    elif check["status"] == check["schema"] == "ok":
        database = "ok"
    else:
        database = "unavailable"
    trees = operational_processes.observe()
    backend_tree = trees["backend"] or {}
    desktop_tree = trees["desktop"] or {}
    return Sample(now(), os.getpid(), start, rss, fds,
                  ram["available"] if ram else None,
                  effective["available"] if effective else None,
                  swap["total"] - swap["free"] if swap else None,
                  data["disk"]["free"], tmp["free"] if tmp else None,
                  sum(row["used_mib"] for row in devices) if devices else None,
                  database, backend_tree.get("rss_bytes"), backend_tree.get("fds"),
                  backend_tree.get("processes"), desktop_tree.get("rss_bytes"),
                  desktop_tree.get("fds"), desktop_tree.get("processes"), trees["desktop_state"])


class Trends:
    """Bounded session evidence. Signals are hypotheses, never leak attribution."""
    def __init__(self):
        self.samples = deque(maxlen=HISTORY)
        self.counts = {}
        self.active = set()
        self.baseline = None

    def clear(self):
        self.samples.clear()
        self.counts.clear()
        self.active.clear()
        self.baseline = None

    def add(self, sample):
        if self.samples:
            previous = self.samples[-1]
            if ((sample.pid, sample.start_ticks) != (previous.pid, previous.start_ticks)
                    or not 0 < sample.at - previous.at <= MAX_GAP):
                self.clear()
        self.samples.append(sample)
        rows = list(self.samples)
        # Capture a fixed baseline after the initial warm-up, not a sliding one
        # that could hide slow growth. A continuity break resets it.
        if self.baseline is None and len(rows) >= 2 * WARMUP:
            window = rows[WARMUP:2 * WARMUP]
            self.baseline = (window[-1].at, median(s.rss_bytes for s in window),
                             median(s.fds for s in window))
        flags = {
            "effective_ram_low": sample.effective_ram_available is not None
                and sample.effective_ram_available < 512 * MIB,
            "disk_low": sample.disk_free < 1024 * MIB,
            "system_tmp_low": sample.tmp_free is not None and sample.tmp_free < 256 * MIB,
            "database_needs_review": sample.database == "needs_review",
            "database_unavailable": sample.database == "unavailable",
            "resource_metrics_unavailable": sample.effective_ram_available is None
                or sample.tmp_free is None,
            "backend_rss_growth": False,
            "backend_fd_growth": False,
        }
        if self.baseline and sample.at - self.baseline[0] >= TREND_SECONDS:
            recent = rows[-WARMUP:]
            rss = median(s.rss_bytes for s in recent)
            fds = median(s.fds for s in recent)
            flags["backend_rss_growth"] = rss - self.baseline[1] >= max(64 * MIB, self.baseline[1] / 2)
            flags["backend_fd_growth"] = fds - self.baseline[2] >= 32
        before = self.active.copy()
        for name, present in flags.items():
            threshold = 1 if name == "database_needs_review" else PERSISTENCE
            self.counts[name] = min(threshold, self.counts.get(name, 0) + 1) if present else 0
            if self.counts[name] >= threshold:
                self.active.add(name)
            elif not present:
                self.active.discard(name)
        return sorted(self.active - before)

    def freshness(self, now):
        """Only the freshness category; never serialize telemetry values."""
        last = self.samples[-1] if self.samples else None
        if last is None:
            return "warming_up"
        return "fresh" if 0 <= now - last.at <= MAX_GAP else "stale"

    def report(self, now):
        freshness = self.freshness(now)
        if freshness == "warming_up":
            return {"state": "warming_up", "samples": 0, "signals": [], "latest": None}
        if freshness == "stale":
            return {"state": "stale", "samples": len(self.samples), "signals": [], "latest": None}
        last = self.samples[-1]
        latest = asdict(last)
        latest.pop("at")
        return {"state": "needs_review" if self.active else "observing",
                "samples": len(self.samples), "sample_age_seconds": round(now-last.at, 1),
                "signals": sorted(self.active), "latest": latest,
                "trend_ready": bool(self.baseline and last.at-self.baseline[0] >= TREND_SECONDS)}


class OperationalMonitor:
    def __init__(self, path, guardian, gpu, *, enabled=True, collector=collect, clock=monotonic,
                 history_version=None, wall_clock=time):
        self.path = path
        self.guardian = guardian
        self.gpu = gpu
        self.enabled = enabled
        self.collector = collector
        self.clock = clock
        self.history_version = history_version
        self.wall_clock = wall_clock
        self.history_session = token_hex(16)
        self.history_last = None
        self.history_unavailable = False
        self.closed = Event()
        self.lock = Lock()
        self.collection_lock = Lock()
        self.trends = Trends()
        self.investigation = None
        self.reproduction = {}
        self.epoch = None
        self.unavailable = False
        self.thread = Thread(target=self.run, name="foundation-operational-monitor", daemon=True)

    def permitted(self):
        return (not self.guardian.status()["stopped"] and all(
            self.guardian.policy.evaluate(action) == Decision.ALLOW
            for action in ("resources.read", "linux.diagnostics.read")))

    def reset(self):
        # Called with self.lock held.
        self.trends.clear()
        self.investigation = None
        self.reproduction = {}
        self.epoch = None
        self.unavailable = False
        self.history_last = None
        self.history_session = token_hex(16)

    def tick(self):
        # One collection including reproduction and persistence at a time.
        # Do not queue overlapping work or block the Guardian/reader locks.
        if not self.collection_lock.acquire(blocking=False):
            return
        try:
            self._tick()
        finally:
            self.collection_lock.release()

    def _tick(self):
        # Lock order is always Guardian then monitor. Never hold either during I/O.
        with self.guardian.lock, self.lock:
            if self.closed.is_set() or not self.enabled or not self.permitted():
                self.reset()
                return
            epoch = self.guardian.epoch
            if self.epoch != epoch:
                self.reset()
                self.epoch = epoch
        try:
            sample = self.collector(self.path, self.gpu, self.clock)
        except (OSError, ValueError, StopIteration, KeyError, IndexError, sqlite3.Error):
            with self.guardian.lock, self.lock:
                if self.closed.is_set() or self.guardian.epoch != epoch or not self.permitted():
                    self.reset()
                    return
                self.trends.clear()
                self.investigation = None
                self.reproduction = {}
                self.history_session = token_hex(16)
                self.history_last = None
                if not self.unavailable:
                    logger.warning("Operational telemetry unavailable")
                self.unavailable = True
            return
        with self.guardian.lock, self.lock:
            if self.closed.is_set() or self.guardian.epoch != epoch or not self.permitted():
                self.reset()
                return
            self.unavailable = False
            before = self.trends.active.copy()
            previous = self.trends.samples[-1] if self.trends.samples else None
            if previous is not None and ((sample.pid, sample.start_ticks) != (previous.pid, previous.start_ticks)
                    or not 0 < sample.at - previous.at <= MAX_GAP):
                self.history_session = token_hex(16)
                self.history_last = None
                self.reproduction = {}
            for signal in self.trends.add(sample):
                logger.warning("Operational review signal: %s", signal)
            signals = sorted(self.trends.active)
            self.investigation = investigate(self.trends.report(sample.at),
                                             list(self.trends.samples), self.trends.baseline)
            due = (self.history_version is not None and
                   (self.history_last is None or sample.at-self.history_last >= 300
                    or before != self.trends.active))
            session = self.history_session
            # A recovered signal may be replayed again on a new incident.
            self.reproduction = {key: row for key, row in self.reproduction.items()
                                 if key in signals}
            pending = [signal for signal in signals if signal not in self.reproduction]
        if pending:
            self.reproduce(pending, session, epoch)
        if due:
            self.persist(sample, signals, session, epoch)

    def reproduce(self, signals, session, epoch):
        def revoked():
            return (self.closed.is_set() or self.guardian.epoch != epoch or not self.permitted())
        try:
            rows = replay_active(signals, cancelled=revoked)
        except PermissionError:
            return
        except TimeoutError:
            # Do not retry on every tick of the same incident.
            rows = [{"signal": signal, "kind": "synthetic_detector_replay",
                     "state": "budget_exhausted", "live_failure_reproduced": False,
                     "root_cause_confirmed": False, "correction_validated": False}
                    for signal in signals]
        with self.guardian.lock, self.lock:
            if revoked() or self.history_session != session:
                return
            for row in rows:
                if row["signal"] in self.trends.active:
                    self.reproduction[row["signal"]] = row

    def persist(self, sample, signals, session, epoch):
        @contextmanager
        def publication():
            with self.guardian.observation_publication(epoch), self.lock:
                if self.closed.is_set() or self.history_session != session:
                    raise PermissionError("Observation session ended")
                yield

        try:
            operational_history.record(
                self.path.parent, session=session, version=self.history_version,
                now=int(self.wall_clock()),
                metrics={key: getattr(sample, key) for key in operational_history.METRICS},
                signals=signals, database=sample.database, publication=publication)
        except (OSError, ValueError, TypeError, OverflowError):
            with self.guardian.lock, self.lock:
                if self.guardian.epoch == epoch and self.permitted() and not self.closed.is_set():
                    if not self.history_unavailable:
                        logger.warning("Operational history unavailable")
                    self.history_unavailable = True
                    # Bound retries under persistent disk or format errors.
                    self.history_last = sample.at
        else:
            with self.guardian.lock, self.lock:
                if self.guardian.epoch == epoch and self.history_session == session:
                    self.history_unavailable = False
                    self.history_last = sample.at

    def history_report(self):
        with self.guardian.lock, self.lock:
            if not self.enabled or self.history_version is None:
                return {"state": "disabled", "items": []}
            if not self.permitted() or self.closed.is_set():
                raise PermissionError("Operational history revoked")
            epoch = self.guardian.epoch
        try:
            rows = operational_history.read_history(self.path.parent, int(self.wall_clock()))
            result = {"state": "available", "items": rows}
        except (OSError, ValueError, TypeError, OverflowError):
            result = {"state": "unavailable", "items": []}
        with self.guardian.lock, self.lock:
            if self.closed.is_set() or self.guardian.epoch != epoch or not self.permitted():
                raise PermissionError("Operational history revoked")
            return result

    def awareness_state(self):
        """Coarse current state, for an already authorized local diagnostic.

        No collection, detailed report, history, investigation or metric
        serialization. The caller must hold its diagnostic publication lease.
        """
        with self.guardian.lock:
            if not self.permitted():
                raise PermissionError("Operational observation revoked")
            if not self.lock.acquire(blocking=False):
                return "unconfirmed"
            try:
                if not self.enabled:
                    return "disabled"
                if self.closed.is_set():
                    return "closed"
                if not self.thread.is_alive():
                    return "worker_not_running"
                if self.epoch != self.guardian.epoch:
                    state = "warming_up"
                elif self.unavailable:
                    state = "unavailable"
                else:
                    state = self.trends.freshness(self.clock())
                if self.closed.is_set():
                    return "closed"
                return state if self.thread.is_alive() else "worker_not_running"
            finally:
                self.lock.release()

    def report(self):
        with self.guardian.lock, self.lock:
            if not self.enabled:
                return {"state": "disabled", "samples": 0, "signals": [], "latest": None}
            if self.closed.is_set() or not self.permitted():
                return {"state": "paused", "samples": 0, "signals": [], "latest": None}
            if self.epoch != self.guardian.epoch:
                return {"state": "warming_up", "samples": 0, "signals": [], "latest": None}
            if self.unavailable:
                return {"state": "unavailable", "samples": 0, "signals": [], "latest": None}
            return dict(self.trends.report(self.clock()), history_state=(
                "disabled" if self.history_version is None else
                "unavailable" if self.history_unavailable else "enabled"))

    def investigation_report(self):
        with self.guardian.lock, self.lock:
            state = ("disabled" if not self.enabled else
                     "paused" if self.closed.is_set() or not self.permitted() else
                     "warming_up" if self.epoch != self.guardian.epoch else
                     "unavailable" if self.unavailable else self.trends.report(self.clock())["state"])
            if state in ("observing", "needs_review") and self.investigation is not None:
                # Never return an internal mutable reference.
                from copy import deepcopy
                return deepcopy(self.investigation)
            return investigate({"state": state}, [], None)

    def reproduction_report(self):
        with self.guardian.lock, self.lock:
            state = ("disabled" if not self.enabled else
                     "paused" if self.closed.is_set() or not self.permitted() else
                     "warming_up" if self.epoch != self.guardian.epoch else
                     "unavailable" if self.unavailable else self.trends.report(self.clock())["state"])
            from copy import deepcopy
            rows = deepcopy(list(self.reproduction.values())) if state == "needs_review" else []
            return {"state": state, "items": rows, "live_failure_reproduced": False,
                    "execution_allowed": False, "installation_allowed": False}

    def correction_report(self):
        # Capture a consistent current snapshot; no Git, disk or inference.
        from copy import deepcopy
        from nexus.operational_correction import prepare_corrections
        with self.guardian.lock, self.lock:
            state = ("disabled" if not self.enabled else
                     "paused" if self.closed.is_set() or not self.permitted() else
                     "warming_up" if self.epoch != self.guardian.epoch else
                     "unavailable" if self.unavailable else self.trends.report(self.clock())["state"])
            investigation = (self.investigation if state == "needs_review" and self.investigation
                             else {"state": state, "findings": []})
            return deepcopy(prepare_corrections(investigation, self.reproduction,
                                                self.history_session, self.history_version))

    def run(self):
        # Delay first collection to avoid competing with startup.
        while not self.closed.wait(INTERVAL):
            self.tick()
