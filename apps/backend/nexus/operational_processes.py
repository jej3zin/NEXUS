"""Bounded observations of the backend and explicitly launched desktop trees.

RSS sums count shared pages more than once. No command lines, environments,
external providers, process names or paths are returned.
"""
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
import os

MAX_PROCESSES = 64
MAX_THREADS = 256
MAX_FDS = 4096
BUDGET_SECONDS = 0.5


@dataclass(frozen=True)
class Identity:
    pid: int
    parent: int
    start: int
    rss: int


def identity(proc, pid):
    fields = (proc / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
    parent, start, rss = int(fields[1]), int(fields[19]), int(fields[21])
    if pid <= 0 or parent < 0 or start < 0 or rss < 0:
        raise ValueError("Invalid process identity")
    return Identity(pid, parent, start, rss * os.sysconf("SC_PAGE_SIZE"))


def same(left, right):
    return (left.pid, left.parent, left.start) == (right.pid, right.parent, right.start)


def bounded_entries(path, maximum, deadline):
    entries = []
    with os.scandir(path) as scan:
        for entry in scan:
            if len(entries) >= maximum or monotonic() >= deadline:
                raise ValueError("Process observation budget exhausted")
            entries.append(entry.name)
    return entries


def children(proc, pid, deadline):
    result = set()
    tasks = proc / str(pid) / "task"
    for tid in bounded_entries(tasks, MAX_THREADS, deadline):
        if monotonic() >= deadline:
            raise ValueError("Process observation budget exhausted")
        with (tasks / tid / "children").open() as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            raise ValueError("Child list exceeds budget")
        result.update(int(value) for value in raw.split())
        if len(result) > MAX_PROCESSES:
            raise ValueError("Process observation budget exhausted")
    return result


def tree(proc, root, deadline):
    pending = [root]
    seen = {}
    rss = fds = 0
    while pending:
        if monotonic() >= deadline or len(seen) >= MAX_PROCESSES:
            raise ValueError("Process observation budget exhausted")
        node = pending.pop()
        if node.pid in seen:
            raise ValueError("Repeated process identity")
        if not same(node, identity(proc, node.pid)):
            raise ValueError("Process identity changed")
        if (proc / str(node.pid)).stat().st_uid != os.getuid():
            raise PermissionError("Process ownership changed")
        count = len(bounded_entries(proc / str(node.pid) / "fd", MAX_FDS, deadline))
        kids = children(proc, node.pid, deadline)
        for pid in sorted(kids):
            child = identity(proc, pid)
            if child.parent != node.pid:
                raise ValueError("Child relationship changed")
            pending.append(child)
        current = identity(proc, node.pid)
        if not same(node, current):
            raise ValueError("Process identity changed")
        seen[node.pid] = (node, kids)
        rss += current.rss
        fds += count
        if len(pending) + len(seen) > MAX_PROCESSES:
            raise ValueError("Process observation budget exhausted")
    # Reject partial totals if processes changed while traversing.
    for pid, (node, kids) in seen.items():
        if monotonic() >= deadline or not same(node, identity(proc, pid)):
            raise ValueError("Process identity changed")
        if children(proc, pid, deadline) != kids:
            raise ValueError("Child relationship changed")
    return {"rss_bytes": rss, "fds": fds, "processes": len(seen)}


def observe(proc=Path("/proc"), *, backend_pid=None, env=None):
    backend_pid = os.getpid() if backend_pid is None else backend_pid
    env = os.environ if env is None else env
    report = {"backend": None, "desktop": None, "desktop_state": "not_managed"}
    try:
        backend = identity(proc, backend_pid)
        report["backend"] = tree(proc, backend, monotonic()+BUDGET_SECONDS)
    except (OSError, ValueError, IndexError, OverflowError):
        pass
    if not env.get("NEXUS_PROFILE_LAUNCHER"):
        return report
    report["desktop_state"] = "unavailable"
    try:
        deadline = monotonic()+BUDGET_SECONDS
        parent, start = map(int, env["NEXUS_PROFILE_LAUNCHER"].split(":"))
        expected = Path(env["NEXUS_PROFILE_DESKTOP"])
        if not expected.is_absolute():
            raise ValueError("Invalid desktop identity")
        backend = identity(proc, backend_pid)
        launcher = identity(proc, parent)
        if parent != backend.parent or start != launcher.start:
            raise ValueError("Launcher identity mismatch")
        if (proc / str(parent)).stat().st_uid != os.getuid():
            raise PermissionError("Launcher ownership mismatch")
        candidates = []
        for pid in children(proc, parent, deadline):
            if pid == backend_pid:
                continue
            child = identity(proc, pid)
            if child.parent != parent:
                raise ValueError("Child relationship changed")
            if (proc / str(pid) / "exe").resolve(strict=True) == expected:
                candidates.append(child)
        if len(candidates) != 1:
            return report
        desktop = candidates[0]
        observed = tree(proc, desktop, deadline)
        if not same(launcher, identity(proc, parent)) or not same(backend, identity(proc, backend_pid)):
            raise ValueError("Launcher relationship changed")
        if not same(desktop, identity(proc, desktop.pid)):
            raise ValueError("Desktop identity changed")
        report["desktop"] = observed
        report["desktop_state"] = "observed"
    except (OSError, ValueError, KeyError, IndexError, OverflowError):
        pass
    return report
