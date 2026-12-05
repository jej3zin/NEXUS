"""Bounded, local-only operational observation for the running Foundation backend."""
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median
from threading import Event, Lock, Thread
from time import monotonic
import logging
import os
import sqlite3

from nexus.guardian import Decision
from nexus.maintenance_check import database_report
from nexus.resources import admission_ram, snapshot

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
    return Sample(now(), os.getpid(), start, rss, fds,
                  ram["available"] if ram else None,
                  effective["available"] if effective else None,
                  swap["total"] - swap["free"] if swap else None,
                  data["disk"]["free"], tmp["free"] if tmp else None,
                  sum(row["used_mib"] for row in devices) if devices else None,
                  database)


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

    def report(self, now):
        last = self.samples[-1] if self.samples else None
        if last is None:
            return {"state": "warming_up", "samples": 0, "signals": [], "latest": None}
        if not 0 <= now - last.at <= MAX_GAP:
            return {"state": "stale", "samples": len(self.samples), "signals": [], "latest": None}
        latest = asdict(last)
        latest.pop("at")
        return {"state": "needs_review" if self.active else "observing",
                "samples": len(self.samples), "sample_age_seconds": round(now-last.at, 1),
                "signals": sorted(self.active), "latest": latest,
                "trend_ready": bool(self.baseline and last.at-self.baseline[0] >= TREND_SECONDS)}


class OperationalMonitor:
    def __init__(self, path, guardian, gpu, *, enabled=True, collector=collect, clock=monotonic):
        self.path = path
        self.guardian = guardian
        self.gpu = gpu
        self.enabled = enabled
        self.collector = collector
        self.clock = clock
        self.closed = Event()
        self.lock = Lock()
        self.trends = Trends()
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
        self.epoch = None
        self.unavailable = False

    def tick(self):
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
                if not self.unavailable:
                    logger.warning("Operational telemetry unavailable")
                self.unavailable = True
            return
        with self.guardian.lock, self.lock:
            if self.closed.is_set() or self.guardian.epoch != epoch or not self.permitted():
                self.reset()
                return
            self.unavailable = False
            for signal in self.trends.add(sample):
                logger.warning("Operational review signal: %s", signal)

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
            return self.trends.report(self.clock())

    def run(self):
        # Delay first collection to avoid competing with startup.
        while not self.closed.wait(INTERVAL):
            self.tick()
