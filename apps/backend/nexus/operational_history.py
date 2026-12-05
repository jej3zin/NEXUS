"""Compact per-profile operational evidence. No user content or shared update journal."""
from contextlib import contextmanager
import json
import os
import re
import secrets
import stat

from nexus.local_credentials import private_lock

NAME = "operational-history.json"
MAX_BYTES = 512 * 1024
MAX_ROWS = 256
HOURS = 168
LEGACY_METRICS = ("rss_bytes", "fds", "host_ram_available", "effective_ram_available",
                  "host_swap_used", "disk_free", "tmp_free", "gpu_used_mib")
METRICS = LEGACY_METRICS + ("backend_tree_rss_bytes", "backend_tree_fds", "backend_tree_processes",
                           "desktop_tree_rss_bytes", "desktop_tree_fds", "desktop_tree_processes")
SIGNALS = frozenset({"effective_ram_low", "disk_low", "system_tmp_low",
                     "database_needs_review", "database_unavailable",
                     "resource_metrics_unavailable", "backend_rss_growth", "backend_fd_growth"})
DB_STATES = frozenset({"ok", "needs_review", "unavailable"})


def integer(value):
    return type(value) is int and 0 <= value <= 2**63-1


@contextmanager
def directory(root):
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("Unsafe operational history directory")
        yield fd
    finally:
        os.close(fd)


def validate_row(row):
    if not isinstance(row, dict) or set(row) != {"session", "version", "hour", "count", "metrics", "signals", "database"}:
        raise ValueError("Invalid history row")
    if (not isinstance(row["session"], str) or not re.fullmatch(r"[a-f0-9]{32}", row["session"])
            or not isinstance(row["version"], str) or not re.fullmatch(r"[0-9A-Za-z.+-]{1,40}", row["version"])
            or not integer(row["hour"]) or not integer(row["count"]) or not 1 <= row["count"] <= 120):
        raise ValueError("Invalid history identity")
    if (not isinstance(row["metrics"], dict) or set(row["metrics"]) != set(METRICS)
            or not isinstance(row["signals"], list)
            or any(not isinstance(x, str) or x not in SIGNALS for x in row["signals"])
            or row["signals"] != sorted(set(row["signals"]))
            or not isinstance(row["database"], list)
            or any(not isinstance(x, str) or x not in DB_STATES for x in row["database"])
            or not row["database"] or row["database"] != sorted(set(row["database"]))):
        raise ValueError("Invalid history metrics")
    for value in row["metrics"].values():
        if value is None:
            continue
        if (not isinstance(value, list) or len(value) != 2
                or not all(integer(x) for x in value) or value[0] > value[1]):
            raise ValueError("Invalid metric range")


def read_rows(fd):
    try:
        handle = os.open(NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except FileNotFoundError:
        return []
    with os.fdopen(handle, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise PermissionError("Unsafe operational history")
        raw = stream.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Oversized operational history")
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError("Invalid operational history")
    seen = set()
    for row in rows:
        # Older evidence has no process-tree totals. Preserve it as unknown.
        if isinstance(row, dict) and isinstance(row.get("metrics"), dict) and set(row["metrics"]) == set(LEGACY_METRICS):
            row["metrics"].update({key: None for key in METRICS if key not in row["metrics"]})
        validate_row(row)
        identity = row["session"], row["hour"]
        if identity in seen:
            raise ValueError("Duplicate history bucket")
        seen.add(identity)
    return rows


def retained(rows, hour):
    if any(row["hour"] > hour for row in rows):
        raise ValueError("History clock moved backwards")
    return [row for row in rows if row["hour"] >= max(0, hour-HOURS+1)]


def read_history(root, now):
    if not integer(now):
        raise ValueError("Invalid history clock")
    with directory(root) as fd:
        rows = retained(read_rows(fd), now//3600)
    return sorted(rows, key=lambda row: row["hour"], reverse=True)


def record(root, *, session, version, now, metrics, signals, database, publication):
    """Aggregate one sampled observation; stage before the revocation-safe rename."""
    if not integer(now) or set(metrics) != set(METRICS):
        raise ValueError("Invalid observation")
    if any(value is not None and not integer(value) for value in metrics.values()):
        raise ValueError("Invalid observation metric")
    hour = now//3600
    with directory(root) as fd, private_lock(fd, ".operational-history.lock"):
        rows = retained(read_rows(fd), hour)
        row = next((r for r in rows if (r["session"], r["hour"]) == (session, hour)), None)
        if row is None:
            row = {"session": session, "version": version, "hour": hour, "count": 0,
                   "metrics": {key: None for key in METRICS}, "signals": [], "database": []}
            rows.append(row)
        if row["version"] != version:
            raise ValueError("History version changed within session")
        row["count"] += 1
        for key, value in metrics.items():
            if value is not None:
                old = row["metrics"][key]
                row["metrics"][key] = [value, value] if old is None else [min(old[0], value), max(old[1], value)]
        row["signals"] = sorted(set(row["signals"]) | set(signals))
        row["database"] = sorted(set(row["database"]) | {database})
        validate_row(row)
        rows = sorted(rows, key=lambda r: r["hour"])[-MAX_ROWS:]
        raw = json.dumps(rows, separators=(",", ":"), allow_nan=False).encode("ascii")
        if len(raw) > MAX_BYTES:
            raise ValueError("Operational history exceeds budget")
        name = ".operational-history-" + secrets.token_hex(12)
        handle = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            with publication():
                os.replace(name, NAME, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
        finally:
            try:
                os.unlink(name, dir_fd=fd)
            except FileNotFoundError:
                pass
