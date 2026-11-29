"""Resolve stable Guardian storage for explicitly provisioned managed launches."""
import os
from pathlib import Path
import stat


def guardian_root(data_root: Path) -> Path:
    override = os.environ.get("NEXUS_GUARDIAN_ROOT")
    if override is None:
        return data_root.parent / "security"
    root = Path(override)
    if not root.is_absolute() or root.resolve().is_relative_to(data_root.parent.parent.resolve()):
        raise ValueError("Managed Guardian must be outside release-specific XDG data")
    for path, check in ((root, stat.S_ISDIR), (root / "guardian.db", stat.S_ISREG),
                        (root / "migration.lock", stat.S_ISREG)):
        meta = path.lstat()
        if not check(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
            raise PermissionError("Unsafe managed Guardian storage")
    if (root / "migration.lock").read_bytes() != b"1":
        raise ValueError("Managed Guardian migration incomplete")
    return root
