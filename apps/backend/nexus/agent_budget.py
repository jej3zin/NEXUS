"""Cooperative admission for specialist inference on one local Foundation database."""
import asyncio
from contextlib import asynccontextmanager, closing, contextmanager
import logging
import math
import sqlite3

from nexus.project_activity import activity_lease
from nexus.resources import admission_ram


class BudgetDenied(PermissionError):
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


class BudgetConflict(ValueError):
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


class GenerationBusy(BudgetConflict):
    def __init__(self, message="Generation busy"):
        super().__init__("busy", message)


class BudgetExpired(TimeoutError):
    reason = "timeout"


def audit_refusal(guardian, operation, reason):
    """Only fixed, low-cardinality codes. Never use an exception message or request data."""
    if operation not in {"submit", "run", "plan", "dot", "preview", "comparison", "project", "batch"}:
        raise ValueError("Unknown budget operation")
    if reason not in {"ram", "cpu", "vram", "memory", "busy", "timeout", "advisory",
                      "dot_time", "dot_tokens", "dot_ledger",
                      "attempts", "resources", "tools", "tokens", "queue"}:
        raise ValueError("Unknown budget reason")
    try:
        with guardian.lock:
            if guardian.shared_control:
                guardian.stop_generation()  # Includes the independent store identity check.
            with closing(sqlite3.connect(guardian.path.resolve().as_uri()+"?mode=rw",
                                         uri=True, timeout=0.15)) as db, db:
                guardian._audit(db, f"agents.budget.{operation}.{reason}", "deny")
    except (AttributeError, OSError, RuntimeError, ValueError, sqlite3.Error):
        # A failed audit must never turn a refusal into a grant or log user data.
        logging.getLogger(__name__).warning("Budget refusal audit unavailable (%s/%s)", operation, reason)


@contextmanager
def audit_budget(guardian, operation):
    try:
        yield
    except (BudgetDenied, BudgetConflict, BudgetExpired) as error:
        audit_refusal(guardian, operation, error.reason)
        raise


@asynccontextmanager
async def budget_timeout(deadline):
    timer = asyncio.timeout_at(deadline)
    try:
        async with timer:
            yield
    except TimeoutError as error:
        if timer.expired():
            raise BudgetExpired("Specialist execution budget exhausted") from error
        raise


def reject_resource_fit(result, message):
    """Separate hardware rejections from an unavailable digest or capability."""
    reasons = {row["reason"] for row in result["rejected"]} & {"ram", "vram"}
    if reasons:
        raise BudgetConflict("memory" if len(reasons) > 1 else reasons.pop(), message)
    raise ValueError(message)


@contextmanager
def inference_slot(path, *, chat=False):
    # Chat preparation/streaming can coexist with other chats. A specialist
    # requires the whole slot. Do not unlink a file while contenders may open it.
    db = path.resolve()
    lock = db.with_name(db.name + ".specialist-inference")
    with activity_lease(lock, shared=chat) as check:
        if check is None:
            raise GenerationBusy("Generation busy")
        yield check


@contextmanager
def specialist_slot(path):
    """One monotonic time origin for admission, inference, tools and publication."""
    with inference_slot(path) as check:
        loop = asyncio.get_running_loop()
        start = loop.time()

        def deadline(profile):
            check()
            end = start + profile["timeout_seconds"]
            # A synchronous operation may delay the asyncio timeout callback.
            if loop.time() >= end:
                raise BudgetExpired("Specialist execution budget exhausted")
            return end

        yield deadline


def require_ram(sample, minimum_mib):
    ram = admission_ram(sample)
    available = ram.get("available") if isinstance(ram, dict) else None
    if type(available) is not int or available < minimum_mib * 1024**2:
        raise BudgetDenied("ram", "Insufficient available RAM for specialist")


def specialist_threads(sample, profile):
    """Recheck effective RAM and bound Ollama workers by the visible CPU quota."""
    require_ram(sample, profile["minimum_available_ram_mib"])
    return min(profile["cpu_threads"], cpu_capacity(sample))


def cpu_capacity(sample):
    # Older snapshots without CPU telemetry only get the minimum worker.
    cpu = sample.get("cpu", {"effective_logical": 1})
    cores = cpu.get("effective_logical") if isinstance(cpu, dict) else None
    if type(cores) not in (int, float) or not math.isfinite(cores) or cores < 1:
        raise BudgetDenied("cpu", "Insufficient effective CPU for specialist")
    return int(cores)
