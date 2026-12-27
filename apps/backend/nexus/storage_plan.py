"""Advisory modular storage plan; no file moves, copying or grants."""
from hashlib import sha256
import json
import os
import stat
from pathlib import Path
from time import monotonic

from .storage_inventory import (inventory, _path, _related, _observe, _walk,
                                BUDGET_SECONDS, InventoryDeadline)

# Logical namespace does not imply independent physical directories.
NAMESPACES = {
    "model_catalog": ("Models/Catalog", "retain_shared_database"),
    "ollama": ("Models/Ollama", "retain_provider_root"),
    "gguf": ("Models/GGUF", "retain_provider_root"),
    "agents": ("Agents", "retain_shared_database"),
    "dots": ("Dots", "retain_shared_database"),
    "skills": ("Skills", "retain_shared_database"),
    "memory": ("Memory", "retain_shared_database"),
    "knowledge": ("Knowledge", "retain_shared_database"),
    "library": ("Library", "retain_uuid_mount"),
    "guardian": ("Guardian", "retain_security_boundary"),
    "workspaces": ("Workspaces", "retain_or_configure"),
    "backups": ("Backups", "retain_or_configure"),
    "logs": ("Logs", "retain_foundation_layout"),
    "cache": ("Cache", "retain_foundation_layout"),
    "tmp": ("Tmp", "retain_foundation_layout"),
}
# Only future artifact namespaces are candidate physical slots. No Guardian,
# Library, shared DB, model blobs, or credentials are proposed for relocation.
SLOTS = ("Models", "Workspaces", "Backups", "Logs", "Cache", "Tmp")
MAX_BYTES = (1 << 63) - 1


def digest(value):
    # Exact metadata/intent fingerprint, NOT a digest of any file or authority.
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()


def _amount(value):
    return type(value) is int and 0 <= value <= MAX_BYTES


def _identity(chain):
    return [item[:2] for item in chain]


def _target(root, sources, reserve, requested, check):
    check()
    try:
        path = _path(root)
    except (ValueError, UnicodeError):
        return {"status": "blocked", "reason": "invalid_target"}, [], None, []
    initial = _observe(path, kind="directory", private=True, check=check)
    if initial["status"] != "observed":
        return initial, [], None, []
    conflicts = []
    # All configured paths matter, even unavailable/disconnected ones. Never
    # measure target capacity using a path under the disconnected mount.
    for key, source in sources.items():
        if "path" in source and _related(path, Path(source["path"])):
            conflicts.append({"domain": key, "reason": "target_overlaps_source"})
    if conflicts:
        return initial, conflicts, None, []
    fd = None
    try:
        fd, before = _walk(path, check)
        if (before[-1][:2] != (initial["device"], initial["inode"])
                or not stat.S_ISDIR(before[-1][2]) or before[-1][2] & 0o077
                or before[-1][3] != os.geteuid()):
            return {**initial, "status": "blocked", "reason": "target_changed"}, [], None, []
        # Detect ancestor aliases with pinned component identities. Sources
        # are rechecked, never followed via symlink. A stale source blocks.
        target_chain = _identity(before)
        for key, source in sources.items():
            check()
            if source.get("status") != "observed":
                continue
            sfd = None
            try:
                sfd, schain = _walk(_path(source["path"]), check)
                sid = (source["device"], source["inode"])
                if schain[-1][:2] != sid:
                    conflicts.append({"domain": key, "reason": "source_changed"})
                elif sid in target_chain or target_chain[-1] in _identity(schain):
                    conflicts.append({"domain": key, "reason": "target_aliases_source"})
            except (OSError, ValueError, RuntimeError):
                conflicts.append({"domain": key, "reason": "source_unavailable"})
            finally:
                if sfd is not None:
                    os.close(sfd)
        if conflicts:
            return initial, conflicts, None, []

        slots = []
        for name in SLOTS:
            check()
            try:
                slot_path = _path(str(path / name))
            except (ValueError, UnicodeError):
                slot = {"status": "blocked", "reason": "slot_path_limit"}
            else:
                slot = _observe(slot_path, kind="directory", private=True,
                                check=check, expected_parent=initial)
            slots.append({"namespace": name, **slot})
            if slot["status"] != "missing":
                conflicts.append({"namespace": name, "reason": "target_slot_not_absent"})

        check()
        vfs = os.fstatvfs(fd)
        if (vfs.f_frsize <= 0 or not 0 <= vfs.f_bavail <= vfs.f_blocks
                or vfs.f_blocks * vfs.f_frsize > MAX_BYTES):
            return {**initial, "status": "blocked", "reason": "invalid_capacity"}, conflicts, None, slots
        total = vfs.f_blocks * vfs.f_frsize
        free = vfs.f_bavail * vfs.f_frsize
        readonly = bool(vfs.f_flag & os.ST_RDONLY)
        writable = os.access(".", os.W_OK | os.X_OK, dir_fd=fd, effective_ids=True)
        # No write test; capacity and access observations only. Reopen the
        # visible root before returning any observations from the pinned fd.
        check()
        again, after = _walk(path, check)
        os.close(again)
        if before != after:
            return {**initial, "status": "blocked", "reason": "target_changed"}, conflicts, None, slots
        sufficient = None if requested is None else free >= reserve + requested
        capacity = {"total_bytes": total, "available_bytes": free,
                    "reserve_bytes": reserve, "requested_bytes_claim": requested,
                    "request_verified": False, "read_only": readonly,
                    "write_access_observed": writable,
                    "reserve_satisfied": free >= reserve, "budget_satisfied": sufficient}
        return initial, conflicts, capacity, slots
    except (OSError, ValueError, RuntimeError):
        return {**initial, "status": "blocked", "reason": "capacity_unavailable"}, conflicts, None, []
    finally:
        if fd is not None:
            os.close(fd)


def preview(*, plan_root, reserve_bytes, requested_bytes=None, **inventory_args):
    if (not _amount(reserve_bytes) or reserve_bytes == 0 or
            (requested_bytes is not None and
             (not _amount(requested_bytes) or reserve_bytes + requested_bytes > MAX_BYTES))):
        raise ValueError("Explicit positive reserve and bounded byte estimates required")
    deadline = monotonic() + BUDGET_SECONDS

    def check():
        if monotonic() >= deadline:
            raise InventoryDeadline("Storage plan deadline exceeded")

    source = inventory(**inventory_args)
    check()
    locations = source["locations"]
    bindings = {}
    for domain, (namespace, strategy) in NAMESPACES.items():
        ref = source["domains"][domain]["location"]
        bindings[domain] = {"namespace": namespace, "location": ref,
                            "status": locations[ref]["status"], "strategy": strategy,
                            "transfer_proposed": False}
    # Even the suggested slots do not constitute a directory creation plan.
    target, conflicts, capacity, slots = _target(
        plan_root, locations, reserve_bytes, requested_bytes, check)
    blockers = []
    if source["conflicts"] or any(v["status"] == "blocked" for v in locations.values()):
        blockers.append("source_inventory_conflict")
    if locations["database"]["status"] != "observed":
        blockers.append("foundation_database_unconfirmed")
    if target["status"] != "observed" or conflicts or capacity is None:
        blockers.append("target_unconfirmed_or_conflicting")
    if capacity is not None:
        if capacity["read_only"] or not capacity["write_access_observed"]:
            blockers.append("target_not_writable")
        if not capacity["reserve_satisfied"] or capacity["budget_satisfied"] is False:
            blockers.append("insufficient_capacity")
    if requested_bytes is None:
        blockers.append("requested_capacity_unknown")
    check()
    plan = {
        "version": 1, "status": "blocked" if blockers else "preview_only",
        "inventory_sha256": digest(source), "inventory": source,
        "logical_domains": bindings, "proposed_root": target,
        "target_conflicts": conflicts, "candidate_slots": slots,
        "capacity": capacity, "reserve_bytes": reserve_bytes,
        "requested_bytes_claim": requested_bytes, "blockers": blockers,
        "metadata_only": True, "content_verified": False,
        "active_installation_verified": False, "migration_authorized": False,
        "apply_supported": False, "review_required": True,
    }
    plan["plan_sha256"] = digest(plan)
    return plan
