"""Offline, print-only package transaction preview. Never executes a transaction."""
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time

from nexus.developer_access import managed_operation
from nexus.developer_apps import (database_source, inventory_command, parse_inventory,
                                  PACKAGE_NAME, MAX_OUTPUT)
from nexus.developer_patch import SHA, digest
from nexus.developer_sandbox import _execute_command
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _write

ACTION = "developer.apps.plan"
CACHE = Path("/var/cache/pacman/pkg")
MAX_PACKAGE = 16 * 1024**2
FILENAME = re.compile(r"[A-Za-z0-9@._+:-]{1,240}\.pkg\.tar\.(?:zst|xz|gz)")
# A conservative policy, not a complete list of system-critical packages.
PROTECTED = frozenset({"pacman", "glibc", "linux", "linux-lts", "systemd",
                       "filesystem", "bash", "sudo", "archlinux-keyring",
                       "endeavouros-keyring", "base", "kernel", "linux-firmware"})


def cache_input(filename, expected_sha):
    if (not isinstance(filename, str) or not FILENAME.fullmatch(filename)
            or filename.startswith(("-", ".")) or not isinstance(expected_sha, str)
            or not SHA.fullmatch(expected_sha)):
        raise ValueError("Invalid cached package identity")
    if CACHE.resolve(strict=True) != CACHE:
        raise PermissionError("Noncanonical package cache")
    directory = CACHE.stat()
    if (not stat.S_ISDIR(directory.st_mode) or directory.st_uid != 0
            or directory.st_mode & 0o022):
        raise PermissionError("Unsafe package cache")
    fd = os.open(CACHE / filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != 0
                or before.st_mode & 0o022 or before.st_nlink != 1
                or not 0 < before.st_size <= MAX_PACKAGE):
            raise PermissionError("Unsafe cached package")
        raw = stream.read(MAX_PACKAGE + 1)
        after = os.fstat(stream.fileno())
    if (len(raw) != before.st_size or len(raw) > MAX_PACKAGE
            or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            or digest(raw) != expected_sha):
        raise PermissionError("Cached package digest mismatch or changed")
    return raw


def validate_request(operation, target, expected_sha):
    if operation == "remove":
        if (not isinstance(target, str) or not PACKAGE_NAME.fullmatch(target)
                or target.startswith(("-", ".")) or expected_sha is not None):
            raise ValueError("Invalid removal target")
        if target in PROTECTED:
            raise PermissionError("Protected package cannot be planned for removal")
    elif operation == "install":
        if (not isinstance(target, str) or not FILENAME.fullmatch(target)
                or target.startswith(("-", ".")) or not isinstance(expected_sha, str)
                or not SHA.fullmatch(expected_sha)):
            raise ValueError("Invalid cached package identity")
    else:
        raise ValueError("Unsupported package plan operation")


def plan_command(operation, target, stage=None):
    """Only fixed print-mode argv, with no sync databases or writable host bind."""
    command = inventory_command()
    if operation == "remove":
        if stage is not None:
            raise ValueError("Unexpected removal staging")
        validate_request(operation, target, None)
        args = ("-R", "--print", "--print-format", "%n %v", "--", target)
    elif operation == "install":
        if stage is None or not isinstance(target, str) or not FILENAME.fullmatch(target):
            raise ValueError("Invalid package staging")
        _canonical(stage, True)
        _canonical(stage / target)
        if {p.name for p in stage.iterdir()} != {target}:
            raise ValueError("Unexpected package staging contents")
        pos = command.index("--chdir")
        command = (*command[:pos], "--ro-bind", str(stage), "/package", *command[pos:])
        args = ("-U", "--print", "--print-format", "%n %v", "--", "/package/" + target)
    else:
        raise ValueError("Unsupported package plan operation")
    return (*command[:-1], *args)


def parse_plan(log, operation, target):
    if not isinstance(log, str) or len(log.encode("utf-8")) > MAX_OUTPUT:
        raise ValueError("Package plan output exceeds capacity")
    # Pacman may emit these fixed informational lines even in print mode.
    informational = {"loading packages...", "checking dependencies...",
                     "resolving dependencies...", "looking for conflicting packages..."}
    rows = [line for line in log.split("\n") if line and line not in informational]
    packages = parse_inventory("\n".join(rows))
    # This first profile refuses cascades, replacements or extra targets.
    if len(packages) != 1 or (operation == "remove" and packages[0]["name"] != target):
        raise ValueError("Unsupported package plan targets")
    if packages[0]["name"] in PROTECTED:
        raise PermissionError("Protected package cannot be planned")
    return packages


def plan_apps(root, guardian, operation, target, *, expected_sha=None, confirm):
    validate_request(operation, target, expected_sha)
    root = Path(root)
    with managed_operation(root, guardian, approval_action=ACTION) as check:
        before = database_source()
        # Reading actual package bytes is covered by the same explicit consent.
        scope = f"apps-plan:{operation}:{target}:{expected_sha or 'local-db'}:print-only"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit package plan confirmation required")
        check()
        if database_source() != before:
            raise PermissionError("System package database changed")
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        manager = root.parents[3]
        _canonical(manager, True)
        with tempfile.TemporaryDirectory(prefix=".developer-app-plan-", dir=manager) as temp:
            temporary = Path(temp)
            stage = None
            if operation == "install":
                raw = cache_input(target, expected_sha)
                stage = temporary / "package"
                stage.mkdir(mode=0o700)
                _write(stage, target, raw)
            deadline = time.monotonic() + 30
            # Capture installed versions independently, including upgrades or
            # downgrades, without assuming absence means installable.
            inventory = _execute_command(inventory_command(), temporary, check, deadline, artifact=False)
            if inventory["exit_code"]:
                raise ValueError("Local package inventory failed")
            installed = {row["name"]: row["version"] for row in parse_inventory(inventory["log"])}
            check()
            result = _execute_command(plan_command(operation, target, stage),
                                      temporary, check, deadline, artifact=False)
            check()
            if database_source() != before:
                raise PermissionError("System package database changed during plan")
            if operation == "install" and cache_input(target, expected_sha) != raw:
                raise PermissionError("Cached package changed during plan")
            if result["exit_code"]:
                raise ValueError(f"Pacman plan refused (exit={result['exit_code']}, "
                                 f"output={result['log'][:1024]!r})")
            packages = parse_plan(result["log"], operation, target)
            for row in packages:
                previous = installed.get(row["name"])
                if operation == "remove" and previous != row["version"]:
                    raise PermissionError("Removal target differs from local inventory")
                row["installed_version"] = previous
            evidence = {"version": 1, "provider": "pacman", "operation": operation,
                        "target": target, "package_sha256": expected_sha,
                        "packages": packages, "inventory_sha256": digest(inventory["log"].encode()),
                        "query_sha256": digest(result["log"].encode()), "read_only": True,
                        "network": "disabled", "transaction_executed": False,
                        "signature_verified": False, "authorization_to_execute": False}
            check()
            return {**evidence, "plan_sha256": digest(json.dumps(
                evidence, sort_keys=True, separators=(",", ":")).encode())}
