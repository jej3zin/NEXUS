"""Read-only inventory of host Arch packages through a fixed offline query.

Only the system-owned local package database is admitted. No package
transactions, refresh, external repositories, arbitrary paths or commands.
"""
import os
from pathlib import Path
import re
import stat
import tempfile
import time

from nexus.developer_access import managed_operation
from nexus.developer_patch import digest
from nexus.developer_sandbox import MAX_OUTPUT, _execute_command, file_size_limit
from nexus.guardian_storage import _canonical

ACTION = "developer.apps.inventory"
DATABASE = Path("/var/lib/pacman")
MAX_PACKAGES = 10000
PACKAGE_NAME = re.compile(r"[A-Za-z0-9@._+-]{1,255}")
PACKAGE_VERSION = re.compile(r"[!-~]{1,255}")


def database_source():
    """Fail closed on a redirected, writable or busy system database."""
    for path in (DATABASE, DATABASE / "local"):
        if path.resolve(strict=True) != path:
            raise PermissionError("Noncanonical system package database")
        meta = path.lstat()
        if (not stat.S_ISDIR(meta.st_mode) or meta.st_uid != 0
                or meta.st_mode & 0o022):
            raise PermissionError("Unsafe system package database")
    if os.path.lexists(DATABASE / "db.lck"):
        raise RuntimeError("System package transaction in progress")
    meta = (DATABASE / "local").stat()
    return meta.st_dev, meta.st_ino, meta.st_mtime_ns, meta.st_ctime_ns


def inventory_command():
    return ("/usr/bin/bwrap", "--unshare-all", "--die-with-parent",
            "--new-session", "--cap-drop", "ALL", "--clearenv",
            "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp",
            "--setenv", "LC_ALL", "C", "--ro-bind", "/usr", "/usr",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib", "/lib64", "--proc", "/proc",
            "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/database",
            "--ro-bind", str(DATABASE / "local"), "/database/local",
            "--chdir", "/tmp", "/usr/bin/prlimit", "--as=1073741824",
            "--cpu=30", f"--fsize={file_size_limit()}", "--nofile=128",
            "--core=0", "--nproc=64", "--", "/usr/bin/pacman",
            "--config", "/dev/null", "--dbpath", "/database",
            "--logfile", "/tmp/pacman.log", "-Q")


def parse_inventory(log):
    if not isinstance(log, str) or len(log.encode("utf-8")) > MAX_OUTPUT:
        raise ValueError("Package inventory exceeds output capacity")
    packages = {}
    for line in log.split("\n"):
        if not line:
            continue
        fields = line.split(" ")
        if len(fields) != 2:
            raise ValueError("Malformed package inventory")
        name, version = fields
        if (not PACKAGE_NAME.fullmatch(name) or not PACKAGE_VERSION.fullmatch(version)
                or "/" in version or name.startswith(("-", ".")) or name in packages
                or len(packages) >= MAX_PACKAGES):
            raise ValueError("Invalid or duplicate package inventory entry")
        packages[name] = version
    return [{"name": name, "version": packages[name]} for name in sorted(packages)]


def inventory_apps(root, guardian, *, confirm):
    """Trusted controller only: inspect the local package database once."""
    root = Path(root)
    with managed_operation(root, guardian, approval_action=ACTION) as check:
        before = database_source()
        scope = "apps-inventory:pacman:local:read-only"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit package inventory confirmation required")
        check()
        if database_source() != before:
            raise PermissionError("System package database changed")
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        manager = root.parents[3]
        _canonical(manager, True)
        with tempfile.TemporaryDirectory(prefix=".developer-inventory-", dir=manager) as temp:
            result = _execute_command(inventory_command(), Path(temp), check,
                                      time.monotonic() + 30, artifact=False)
            check()
            if result["exit_code"] != 0:
                raise ValueError(f"Pacman inventory failed (exit={result['exit_code']}, "
                                 f"output={result['log'][:1024]!r})")
            if database_source() != before:
                raise PermissionError("System package database changed during query")
            packages = parse_inventory(result["log"])
            check()
            return {"provider": "pacman", "scope": "system-local-packages",
                    "read_only": True, "network": "disabled", "count": len(packages),
                    "packages": packages, "output_sha256": digest(result["log"].encode("utf-8"))}
