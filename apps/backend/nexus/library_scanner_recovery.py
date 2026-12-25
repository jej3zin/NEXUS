"""Explicit, passive reconciliation of a retained scanner admission marker.

The operator must first ensure the previous worker has ended. No process is
signalled and no arbitrary unit, path or command is accepted from a marker.
This is a cooperative same-user recovery gate, not proof against hostile
processes sharing the same UID or a broken kernel/service manager.
"""
import os
from pathlib import Path
import subprocess
from time import monotonic

from .library_scanner_admission import _recovery_lease, validate_unit, AdmissionUnavailable
from .library_scanner_executor import _environment

RECOVER = "library.quarantine.scanner.recover"
_FIELDS = ("LoadState", "ActiveState", "MainPID", "ControlPID", "ControlGroup")


def _manager(arguments):
    result = subprocess.run(
        ["/usr/bin/systemctl", "--user", "--no-pager", *arguments],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env=_environment(), timeout=3, check=False)
    if len(result.stdout) > 64 * 1024:
        raise ValueError("Recovery manager response too large")
    return result.returncode, result.stdout.decode("utf-8", errors="strict")


def _unit_status(unit):
    args = ["show", "--all", unit]
    for field in _FIELDS:
        args.extend(("-p", field))
    code, output = _manager(args)
    pairs = [line.split("=", 1) for line in output.splitlines()]
    if any(len(pair) != 2 for pair in pairs) or len(pairs) != len(_FIELDS):
        return None
    props = dict(pairs)
    if set(props) != set(_FIELDS):
        return None
    if props["MainPID"] != "0" or props["ControlPID"] != "0":
        return None
    if props["LoadState"] == "not-found":
        if code not in (0, 1) or props["ActiveState"] != "inactive" or props["ControlGroup"]:
            return None
    elif (code != 0 or props["LoadState"] != "loaded"
          or props["ActiveState"] not in ("inactive", "failed")):
        return None
    return props["ControlGroup"]


def _jobs_empty(unit):
    code, output = _manager(["list-jobs", "--plain", "--no-legend"])
    if code != 0:
        return False
    for line in output.splitlines():
        if not line.strip() or line.strip() == "No jobs running.":
            continue
        parts = line.split()
        # Reject unreadable/malformed output and pending scanner jobs.
        if len(parts) < 4 or not parts[0].isdigit() or parts[1] == unit:
            return False
    return True


def _launchers_absent():
    """Conservative: reject ANY visible same-user systemd-run launcher.

    Only process names are read, never other process arguments/environments.
    Missing or unreadable process information is not a positive observation,
    except a process that disappeared during this read.
    """
    deadline = monotonic() + 3
    with os.scandir("/proc") as entries:
        for index, entry in enumerate(entries):
            if index >= 32768 or monotonic() >= deadline:
                return False
            if not entry.name.isascii() or not entry.name.isdecimal():
                continue
            try:
                if entry.stat(follow_symlinks=False).st_uid != os.getuid():
                    continue
                with open(entry.path + "/comm", "rb") as stream:
                    name = stream.read(64)
                if name.rstrip(b"\n") == b"systemd-run":
                    return False
            except FileNotFoundError:
                continue
    return True


def _cgroup_root():
    return Path(f"/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service")


def _cgroups_empty(unit, manager_group):
    """Check the usual per-user cgroup v2 tree, including descendants."""
    root = _cgroup_root()
    if not root.is_dir() or not (root / "cgroup.events").is_file():
        return False
    if manager_group:
        group = Path("/sys/fs/cgroup" + manager_group)
        if (not manager_group.startswith("/user.slice/") or ".." in manager_group.split("/")
                or not group.is_relative_to(root) or group.name != unit):
            return False
    else:
        group = None

    def fail(error):
        raise error

    def empty(path):
        try:
            with (path / "cgroup.events").open("r", encoding="ascii") as stream:
                lines = stream.read(4096).splitlines()
            return [line for line in lines if line.startswith("populated ")] == ["populated 0"]
        except FileNotFoundError:
            # A disappearing group is acceptable only if the directory vanished.
            return not path.exists()

    deadline = monotonic() + 3
    for index, (directory, dirs, _) in enumerate(os.walk(root, followlinks=False, onerror=fail)):
        if index >= 4096 or monotonic() >= deadline:
            return False
        if len(dirs) > 4096:
            return False
        path = Path(directory)
        if path.name == unit:
            if not empty(path):
                return False
            # populated includes descendants; no need to enumerate them.
            dirs.clear()
    return group is None or empty(group)


def _safe_to_reconcile(unit):
    """Require two consistent manager observations around the local checks."""
    validate_unit(unit)
    try:
        first = _unit_status(unit)
        if first is None or not _jobs_empty(unit):
            return False
        if not _launchers_absent() or not _cgroups_empty(unit, first):
            return False
        return (_jobs_empty(unit) and _unit_status(unit) == first
                and _launchers_absent())
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError):
        return False


def guarded_recover_admission(guardian, expected_unit, *, cancelled, runtime=None):
    """Trusted operator entry point; no default grants or public route.

    Caller must have stopped the original controller/worker and checked it
    will not submit another launch. The dedicated permission authorizes only
    marker reconciliation. Runtime override is for trusted test configuration.
    No item verdict, release, service stop or production activation occurs.
    """
    unit = validate_unit(expected_unit)
    actions = (RECOVER,)
    with guardian.lock:
        epoch = guardian.epoch
        guardian.require(RECOVER)
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise PermissionError("Recovery authorization revoked")

    def check():
        if cancelled():
            raise InterruptedError("Recovery cancelled")
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise PermissionError("Recovery authorization revoked")

    check()
    with _recovery_lease(unit, runtime) as clear:
        check()
        if not _safe_to_reconcile(unit):
            raise AdmissionUnavailable("Scanner inactivity not confirmed; marker retained")
        with guardian.authorized_publication(epoch, actions):
            check()
            clear()
    return unit
