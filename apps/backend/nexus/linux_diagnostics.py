"""Read-only inventory of the running NEXUS process and its local data."""

import os
from pathlib import Path
import shutil
import stat
import sys


def inventory(root: Path) -> dict:
    if sys.platform != "linux":
        raise NotImplementedError("Linux diagnostics unavailable on this platform")

    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        database = _has_type(directory, "nexus.db", stat.S_ISREG)
        vault = _has_type(directory, "Vault", stat.S_ISDIR)
    finally:
        os.close(directory)

    kernel = os.uname()
    return {
        "kernel": {"release": kernel.release, "architecture": kernel.machine},
        "backend_pid": os.getpid(),
        "data": {"database": database, "vault": vault},
        "tools": {
            name: shutil.which(name, path="/usr/local/bin:/usr/bin:/bin") is not None
            for name in ("ollama", "nvidia-smi", "bwrap")
        },
    }


def _has_type(directory, name, matches):
    try:
        return matches(os.stat(name, dir_fd=directory, follow_symlinks=False).st_mode)
    except FileNotFoundError:
        return False
