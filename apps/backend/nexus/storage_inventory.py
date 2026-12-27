"""Bounded, metadata-only operator inventory. Never an execution grant.

Linux only. No service connections, directory listings, DB opens or content
reads. Paths are observations/claims, not migration targets or ownership proofs.
"""
import os
from pathlib import Path
import re
import stat
from time import monotonic

from .library_volumes import inspect_volume
from .library_volume_handle import pin_volume

MAX_PATH_BYTES = 4096
MAX_COMPONENTS = 32
BUDGET_SECONDS = 5
UUID = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,127}", re.ASCII)
SHA = re.compile(r"[0-9a-f]{40}")


class InventoryDeadline(Exception):
    """No partial inventory can be used after budget exhaustion."""


def _path(raw):
    if (not isinstance(raw, str) or not raw.startswith("/") or
            any(ord(c) < 32 or ord(c) == 127 for c in raw)):
        raise ValueError("Invalid absolute inventory path")
    if len(os.fsencode(raw)) > MAX_PATH_BYTES:
        raise ValueError("Inventory path exceeds limit")
    parts = raw.split("/")[1:]
    if (not parts or len(parts) > MAX_COMPONENTS or
            any(p in ("", ".", "..") or len(os.fsencode(p)) > 255 for p in parts)
            or parts[0] in {"proc", "sys", "dev"}):
        raise ValueError("Unsafe inventory path")
    return Path(raw)


def _related(a, b):
    return a == b or a.is_relative_to(b) or b.is_relative_to(a)


def _walk(path, check):
    """Open each component with O_PATH; no file content or symlink traversal."""
    flags = os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open("/", flags | os.O_DIRECTORY)
    chain = []
    try:
        for component in path.parts[1:]:
            check()
            child = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            if stat.S_ISLNK(info.st_mode):
                raise PermissionError("Symlink in path")
            chain.append((info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_nlink))
        return fd, tuple(chain)
    except BaseException:
        os.close(fd)
        raise


def _observe(path, *, kind, private, check, expected_parent=None):
    check()
    result = {"path": str(path), "status": "blocked"}
    try:
        fd, before = _walk(path, check)
        try:
            old = os.fstat(fd)
            if expected_parent is not None:
                parent = before[-2]
                if (parent[:2] != (expected_parent["device"], expected_parent["inode"])
                        or parent[2] & 0o077 or parent[3] != os.geteuid()):
                    return {**result, "reason": "parent_identity_changed"}
            if not (stat.S_ISDIR(old.st_mode) if kind == "directory"
                    else stat.S_ISREG(old.st_mode)):
                return {**result, "reason": "wrong_type"}
            if kind == "file" and old.st_nlink != 1:
                return {**result, "reason": "hardlink"}
            if private and (old.st_uid != os.geteuid() or old.st_mode & 0o077):
                return {**result, "reason": "not_private"}
            if kind == "directory" and not os.access(
                    ".", os.R_OK | os.X_OK, dir_fd=fd, effective_ids=True):
                return {**result, "reason": "permission_denied"}
            # Rewalk the namespace and compare every component, not only leaf.
            check()
            again, after = _walk(path, check)
            try:
                now = os.fstat(again)
                if before != after or (old.st_mode, old.st_uid, old.st_nlink) != (
                        now.st_mode, now.st_uid, now.st_nlink):
                    return {**result, "reason": "identity_changed"}
            finally:
                os.close(again)
            check()
            return {"path": str(path), "status": "observed",
                    "device": old.st_dev, "inode": old.st_ino}
        finally:
            os.close(fd)
    except FileNotFoundError:
        return {**result, "status": "missing", "reason": "not_found"}
    except (OSError, ValueError, RuntimeError):
        return {**result, "reason": "unsafe_or_inaccessible"}


def inventory(*, foundation_root=None, ollama_root=None, gguf_root=None,
              workspace_root=None, backups_root=None, library_mount=None,
              library_uuid=None, env=None, home=None):
    """Only a fixed set of operator- or configuration-selected locations.

    No automatic host search. Managed claims are never verified release
    attestations; this inventory doesn't even open a Guardian DB or marker.
    """
    env = os.environ if env is None else env
    deadline = monotonic() + BUDGET_SECONDS

    def check():
        if monotonic() >= deadline:
            raise InventoryDeadline("Inventory deadline exceeded")

    loc = {}
    domains = {}

    def add(name, raw, source, *, kind="directory", private=False, parent=None):
        check()
        if raw is None:
            loc[name] = ({"status": "blocked", "reason": "parent_unavailable", "source": source}
                         if parent is not None else {"status": "not_configured", "source": source})
            return
        try:
            p = _path(raw)
        except (ValueError, UnicodeError):
            loc[name] = {"status": "blocked", "reason": "invalid_path", "source": source}
            return
        if parent is not None and loc[parent]["status"] != "observed":
            loc[name] = {"path": str(p), "status": "blocked",
                         "reason": "parent_unavailable", "source": source}
            return
        loc[name] = {**_observe(p, kind=kind, private=private, check=check,
                                expected_parent=loc[parent] if parent is not None else None),
                     "source": source}

    if foundation_root is None:
        source = "XDG_DATA_HOME" if env.get("XDG_DATA_HOME") else "home_default"
        prefix = env.get("XDG_DATA_HOME") or str(Path.home() if home is None else home) + "/.local/share"
        # Validate the raw prefix before appending, not after Path normalizes it.
        try:
            root = str(_path(prefix) / "nexus" / "foundation")
        except (ValueError, UnicodeError):
            root = ""
    else:
        source, root = "operator", foundation_root
    add("foundation", root, source, private=True)
    try:
        root_path = _path(root)
    except (ValueError, UnicodeError):
        root_path = None
    for name, suffix, kind in (("database", "nexus.db", "file"),
                               ("logs", "logs", "directory"),
                               ("cache", "cache", "directory"),
                               ("tmp", "tmp", "directory")):
        add(name, str(root_path / suffix) if root_path else None, "foundation_layout",
            kind=kind, private=True, parent="foundation")

    # Recognize managed layout even with missing environment: no fallback.
    layout = bool(root_path and len(root_path.parents) >= 4 and
                  root_path.name == "foundation" and root_path.parent.name == "nexus"
                  and root_path.parents[2].name == "state"
                  and root_path.parents[3].name == "managed")
    release, security = env.get("NEXUS_MANAGED_RELEASE"), env.get("NEXUS_GUARDIAN_ROOT")
    managed = layout or release is not None or security is not None
    if managed:
        valid = False
        if layout and isinstance(release, str) and SHA.fullmatch(release) and security:
            try:
                valid = (_path(security) == root_path.parents[3].parent / "security"
                         and root_path.parents[1].name == release
                         and env.get("NEXUS_SESSION_MODE") != "private")
            except (ValueError, UnicodeError):
                pass
        if valid:
            add("security", security, "managed_environment_claim", private=True)
            add("guardian_db", str(_path(security) / "guardian.db"),
                "managed_layout_claim", kind="file", private=True, parent="security")
        else:
            loc["security"] = {"status": "blocked", "reason": "inconsistent_managed_claim"}
            loc["guardian_db"] = {"status": "blocked", "reason": "inconsistent_managed_claim"}
        domains["guardian"] = {"location": "guardian_db", "authority_verified": False,
                               "independent_claim": valid}
    else:
        domains["guardian"] = {"location": "database", "authority_verified": False,
                               "independent_claim": False}

    selected = ollama_root if ollama_root is not None else env.get("OLLAMA_MODELS")
    for name, raw, src in (
            ("ollama", selected, "operator" if ollama_root is not None else
             "OLLAMA_MODELS_claim" if selected else "unconfirmed"),
            ("gguf", gguf_root, "operator"),
            ("workspaces", workspace_root, "operator"),
            ("backups", backups_root, "operator")):
        add(name, raw, src)

    # Library mount may be absent despite a directory with the old name.
    if library_mount is None and library_uuid is None:
        loc["library"] = {"status": "not_configured", "source": "operator"}
    else:
        try:
            p = _path(library_mount)
            if not isinstance(library_uuid, str) or not UUID.fullmatch(library_uuid):
                raise ValueError("Invalid UUID")
            check()
            # Reject symlink components before invoking the existing mount
            # resolver. A missing path can still correspond to an absent disk.
            seen = _observe(p, kind="directory", private=False, check=check)
            loc["library"] = {"path": str(p), "status": "blocked", "source": "operator",
                              "reason": "volume_identity_unconfirmed", "expected_uuid": library_uuid}
            if seen["status"] != "blocked":
                state = inspect_volume(library_uuid, str(p))["status"]
                check()
                if state == "disconnected":
                    loc["library"].update(status="disconnected", reason="volume_absent")
                if state == "available" and seen["status"] == "observed":
                    with pin_volume(library_uuid, str(p)) as fd:
                        check()
                        info = os.fstat(fd)
                        if (seen["device"], seen["inode"]) == (info.st_dev, info.st_ino):
                            loc["library"] = {**seen, "source": "operator",
                                              "volume_identity_observed": True, "expected_uuid": library_uuid}
        except (OSError, ValueError, RuntimeError, KeyError, UnicodeError):
            loc["library"] = {"status": "blocked", "source": "operator",
                              "reason": "volume_identity_unconfirmed"}

    # No arbitrary domains may overlap another domain or protected profile.
    # Intentional foundation children and shared DB logical references are not
    # separate stores. Detect same-inode aliases as well as lexical overlaps.
    names = ("foundation", "security", "ollama", "gguf", "workspaces", "backups", "library")
    conflicts = []
    for i, a in enumerate(names):
        for b in names[i+1:]:
            x, y = loc.get(a, {}), loc.get(b, {})
            if "path" not in x or "path" not in y:
                continue
            alias = (x.get("status") == y.get("status") == "observed" and
                     (x["device"], x["inode"]) == (y["device"], y["inode"]))
            if alias or _related(Path(x["path"]), Path(y["path"])):
                conflicts.append([a, b])
    for pair in conflicts:
        for name in pair:
            loc[name]["status"] = "blocked"
            loc[name]["reason"] = "domain_overlap"
    # Propagate protected root failure to child observations.
    for name, parent in (("database","foundation"), ("logs","foundation"),
                         ("cache","foundation"), ("tmp","foundation"),
                         ("guardian_db","security")):
        if name in loc and loc.get(parent, {}).get("status") == "blocked":
            loc[name]["status"] = "blocked"
            loc[name]["reason"] = "parent_unavailable"

    for name in ("agents", "dots", "skills", "memory", "knowledge", "model_catalog"):
        domains[name] = {"location": "database", "shared_store": True}
    for name in ("ollama", "gguf", "workspaces", "backups", "library", "logs", "cache", "tmp"):
        domains[name] = {"location": name}
    check()
    return {"version": 1, "metadata_only": True, "profile": "managed_claim" if managed else "standalone",
            "authority_verified": False, "migration_authorized": False,
            "inference_executed": False, "locations": loc, "domains": domains,
            "conflicts": conflicts}
