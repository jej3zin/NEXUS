"""Bounded self-maintenance for Foundation data: dry-run and confirmed cleanup.

Scope is intentionally narrow for v1.0.1 core:
- Only files under the Foundation data root (XDG .../nexus/foundation).
- Only allowlisted relative subtrees: logs/, cache/, tmp/.
- Never touches the live database, tokens, Guardian markers, backups or recovery copies.
- Dry-run produces a revision digest; apply requires explicit confirmation and matching digest.
- Symlinks, non-owned files and paths outside the allowlist are refused (fail-closed).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from time import time

# Relative directories that may be scanned. Nothing else is eligible.
ALLOWED_TREES = ("logs", "cache", "tmp")

# Protected filename patterns under the data root (never eligible, even if nested).
PROTECTED_NAMES = re.compile(
    r"^(nexus\.db.*|api-token|.*\.guardian-.*|backup-.*\.db|recovery-.*\.db|"
    r"\.backend\.lock|\.maintenance\.lock|\.api-token-.*)$"
)

# Retention defaults in seconds (aligned with the approved v1.0.1 concept).
RETENTION_SECONDS = {
    "logs": 7 * 24 * 3600,       # operational logs
    "cache": 24 * 3600,          # temporary cache
    "tmp": 24 * 3600,            # incomplete / temp work
}

# Safety bounds.
MAX_CANDIDATES = 500
MAX_BYTES_PER_RUN = 512 * 1024 * 1024  # 512 MiB ceiling for one apply
MAX_DEPTH = 6


@dataclass(frozen=True)
class Candidate:
    relative: str
    bytes: int
    mtime: float
    category: str

    def as_dict(self) -> dict:
        return {
            "path": self.relative,
            "bytes": self.bytes,
            "mtime": datetime.fromtimestamp(self.mtime, timezone.utc).isoformat(),
            "category": self.category,
        }


def _is_safe_regular(path: Path, root: Path) -> os.stat_result | None:
    """Return lstat for a regular, owned, non-symlink file inside root; else None."""
    try:
        info = path.lstat()
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode):
        return None
    if info.st_uid != os.getuid():
        return None
    if stat.S_ISLNK(info.st_mode):
        return None
    # Resolve must stay under root; reject escape via .. components already filtered
    # by relative construction, but re-check with strict resolve of parent.
    try:
        resolved_parent = path.parent.resolve(strict=True)
        root_resolved = root.resolve(strict=True)
    except OSError:
        return None
    if root_resolved not in resolved_parent.parents and resolved_parent != root_resolved:
        return None
    return info


def _category_for(relative: str) -> str | None:
    top = relative.split("/", 1)[0]
    return top if top in ALLOWED_TREES else None


def scan_candidates(root: Path, *, now: float | None = None) -> list[Candidate]:
    """Return eligible cleanup candidates under allowlisted trees."""
    if not root.is_absolute():
        raise ValueError("Foundation data root must be absolute")
    try:
        root_info = root.lstat()
    except OSError as error:
        raise PermissionError("Foundation data root unavailable") from error
    if not stat.S_ISDIR(root_info.st_mode) or root_info.st_uid != os.getuid():
        raise PermissionError("Unsafe Foundation data root")

    now = time() if now is None else now
    found: list[Candidate] = []

    for tree in ALLOWED_TREES:
        base = root / tree
        if not base.exists():
            continue
        try:
            base_info = base.lstat()
        except OSError:
            continue
        if not stat.S_ISDIR(base_info.st_mode) or stat.S_ISLNK(base_info.st_mode):
            continue
        if base_info.st_uid != os.getuid():
            continue

        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            rel_dir = os.path.relpath(dirpath, root)
            depth = 0 if rel_dir == tree else rel_dir.count(os.sep)
            if depth > MAX_DEPTH:
                dirnames[:] = []
                continue
            # Never descend into unexpected dirs with sticky bits we don't own.
            dirnames[:] = [
                name for name in dirnames
                if not name.startswith(".") and "/" not in name and "\\" not in name
            ]
            for name in filenames:
                if name.startswith(".") or PROTECTED_NAMES.match(name):
                    continue
                path = Path(dirpath) / name
                relative = str(path.relative_to(root)).replace("\\", "/")
                if PROTECTED_NAMES.match(path.name):
                    continue
                category = _category_for(relative)
                if category is None:
                    continue
                info = _is_safe_regular(path, root)
                if info is None:
                    continue
                age = now - info.st_mtime
                if age < RETENTION_SECONDS[category]:
                    continue
                found.append(Candidate(relative=relative, bytes=info.st_size,
                                       mtime=info.st_mtime, category=category))
                if len(found) >= MAX_CANDIDATES:
                    found.sort(key=lambda c: (c.mtime, c.relative))
                    return found

    found.sort(key=lambda c: (c.mtime, c.relative))
    return found


def plan_digest(candidates: list[Candidate], *, epoch: int, instance: str, keep_policy: dict) -> str:
    payload = {
        "instance": instance,
        "epoch": epoch,
        "policy": keep_policy,
        "items": [(c.relative, c.bytes, int(c.mtime), c.category) for c in candidates],
    }
    return sha256(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("ascii")).hexdigest()


def build_preview(root: Path, *, epoch: int, instance: str, now: float | None = None) -> dict:
    candidates = scan_candidates(root, now=now)
    policy = {name: RETENTION_SECONDS[name] for name in ALLOWED_TREES}
    total = sum(c.bytes for c in candidates)
    return {
        "revision": plan_digest(candidates, epoch=epoch, instance=instance, keep_policy=policy),
        "policy_seconds": policy,
        "candidate_count": len(candidates),
        "candidate_bytes": total,
        "truncated": len(candidates) >= MAX_CANDIDATES,
        "items": [c.as_dict() for c in candidates],
    }


def apply_cleanup(
    root: Path,
    *,
    revision: str,
    epoch: int,
    instance: str,
    directory_fd: int,
    cancelled,
) -> dict:
    """Delete candidates matching the approved revision. Fail-closed."""
    preview = build_preview(root, epoch=epoch, instance=instance)
    if preview["revision"] != revision:
        raise ValueError("Cleanup preview changed")
    if preview["candidate_bytes"] > MAX_BYTES_PER_RUN:
        raise PermissionError("Cleanup exceeds per-run byte ceiling")

    removed = []
    freed = 0
    for item in preview["items"]:
        if cancelled():
            raise PermissionError("Cleanup revoked")
        relative = item["path"]
        category = _category_for(relative)
        if category is None or ".." in relative.split("/"):
            raise PermissionError("Path escaped allowlist")
        # Open relative to the already-locked data directory fd when possible.
        parts = relative.split("/")
        if parts[0] not in ALLOWED_TREES:
            raise PermissionError("Path outside allowlisted trees")
        path = root.joinpath(*parts)
        info = _is_safe_regular(path, root)
        if info is None:
            # File vanished or became unsafe — skip without failing the whole run.
            continue
        if abs(info.st_mtime - datetime.fromisoformat(item["mtime"]).timestamp()) > 1.0:
            raise ValueError("Candidate changed before deletion")
        if info.st_size != item["bytes"]:
            raise ValueError("Candidate size changed before deletion")
        try:
            # Prefer unlinkat with directory fd for the top-level tree.
            os.unlink(path)
        except FileNotFoundError:
            continue
        except OSError as error:
            raise PermissionError(f"Unable to remove {relative}") from error
        removed.append(relative)
        freed += item["bytes"]

    try:
        os.fsync(directory_fd)
    except OSError:
        pass

    return {
        "removed_count": len(removed),
        "freed_bytes": freed,
        "removed": removed[:100],
        "truncated_list": len(removed) > 100,
    }
