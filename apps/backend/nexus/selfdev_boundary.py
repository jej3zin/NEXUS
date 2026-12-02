"""Read-only Linux maintenance identity and storage preflight.

Not a sandbox or proof of human presence. Run in a separately provisioned,
trusted maintenance process, never in an agent or candidate process.
"""
import os
from pathlib import Path
import stat


def _check_uid(value):
    if type(value) is not int or not 0 < value < 2**32 - 1:
        raise ValueError("A non-root Linux UID is required")


def _check_directory(path, uid, *, private):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise PermissionError("Storage path includes a non-directory or symlink")
    if info.st_uid not in ({uid} if private else {0, uid}):
        raise PermissionError("Unexpected storage directory owner")
    mask = 0o077 if private else 0o022
    if info.st_mode & mask:
        raise PermissionError("Unsafe storage directory permissions")


def _check_file(path, uid):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid
            or info.st_mode & 0o077 or info.st_nlink != 1):
        raise PermissionError("Unsafe maintenance database or sidecar")


def check_maintenance_boundary(*, maintenance_uid, agent_uid, storage):
    """Fail closed on unsafe local identity or storage metadata.

    Both UIDs and the storage path must come from trusted deployment policy,
    not a proposal. No provisioning, chmod, credential switching or execution.
    Results are point-in-time checks, not authorization to open arbitrary files.
    """
    _check_uid(maintenance_uid)
    _check_uid(agent_uid)
    if maintenance_uid == agent_uid:
        raise PermissionError("Maintenance and agent identities must differ")
    if not hasattr(os, "getresuid"):
        raise RuntimeError("Linux UID inspection required")
    if os.getresuid() != (maintenance_uid,) * 3:
        raise PermissionError("Process identity does not match maintenance policy")
    root = Path(storage)
    if root.anchor != "/" or ".." in root.parts or root == Path("/"):
        raise ValueError("An absolute private storage path is required")
    for parent in reversed(root.parents):
        _check_directory(parent, maintenance_uid, private=False)
    _check_directory(root, maintenance_uid, private=True)
    for name in ("review.db", "guardian.db"):
        database = root / name
        _check_file(database, maintenance_uid)
        for suffix in ("-wal", "-shm", "-journal"):
            try:
                _check_file(root / (name + suffix), maintenance_uid)
            except FileNotFoundError:
                pass
    return {"maintenance_uid": maintenance_uid, "agent_uid": agent_uid,
            "identity_and_storage_checked": True, "sandbox_verified": False,
            "human_authenticated": False}
