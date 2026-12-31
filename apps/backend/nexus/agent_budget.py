"""Cooperative admission for specialist inference on one local Foundation database."""
import asyncio
from contextlib import contextmanager
import math

from nexus.project_activity import activity_lease
from nexus.resources import admission_ram


class GenerationBusy(ValueError):
    pass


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
                raise TimeoutError("Specialist execution budget exhausted")
            return end

        yield deadline


def specialist_threads(sample, profile):
    """Recheck effective RAM and bound Ollama workers by the visible CPU quota."""
    ram = admission_ram(sample)
    available = ram.get("available") if isinstance(ram, dict) else None
    if type(available) is not int or available < profile["minimum_available_ram_mib"] * 1024**2:
        raise PermissionError("Insufficient available RAM for specialist")
    return min(profile["cpu_threads"], cpu_capacity(sample))


def cpu_capacity(sample):
    # Older snapshots without CPU telemetry only get the minimum worker.
    cpu = sample.get("cpu", {"effective_logical": 1})
    cores = cpu.get("effective_logical") if isinstance(cpu, dict) else None
    if type(cores) not in (int, float) or not math.isfinite(cores) or cores < 1:
        raise PermissionError("Insufficient effective CPU for specialist")
    return int(cores)
