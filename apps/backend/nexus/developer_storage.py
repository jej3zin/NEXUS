"""Read-only host storage diagnostics. Never creates or restores a snapshot."""
import os
from pathlib import Path
import re
import stat

from nexus.developer_access import managed_operation
from nexus.developer_app_recovery import encoded
from nexus.developer_patch import digest
from nexus.guardian_storage import _canonical

ACTION = "developer.apps.storage.inspect"
MAX_MOUNTINFO = 2 * 1024**2
MAX_MOUNTS = 8192
SYSTEM_PATHS = ("/", "/usr", "/etc", "/var", "/var/lib/pacman", "/boot",
                "/efi", "/boot/efi")
TOOLS = ("btrfs", "snapper", "timeshift", "lvs", "lvcreate", "zfs", "rsync")
ESCAPE = re.compile(r"\\([0-7]{3})")
DEVICE = re.compile(r"[0-9]+:[0-9]+")


def unescape(value):
    return ESCAPE.sub(lambda m: chr(int(m[1], 8)), value)


def mountinfo():
    with open("/proc/self/mountinfo", "rb") as stream:
        raw = stream.read(MAX_MOUNTINFO + 1)
    if len(raw) > MAX_MOUNTINFO:
        raise ValueError("Mount table exceeds diagnostic capacity")
    return raw


def parse_mountinfo(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_MOUNTINFO:
        raise ValueError("Invalid mount table capacity")
    records = []
    ids = set()
    for line in raw.decode("utf-8", errors="strict").splitlines():
        fields = line.split(" ")
        if len(records) >= MAX_MOUNTS or fields.count("-") != 1:
            raise ValueError("Invalid mount table")
        separator = fields.index("-")
        if separator < 6 or len(fields) != separator + 4:
            raise ValueError("Invalid mount entry")
        mid, parent, device, fsroot, point, opts = fields[:6]
        if (not mid.isascii() or not mid.isdecimal() or not parent.isascii()
                or not parent.isdecimal() or not DEVICE.fullmatch(device)
                or mid in ids or not opts):
            raise ValueError("Invalid mount identity")
        fsroot, point = unescape(fsroot), unescape(point)
        if (not fsroot.startswith("/") or not point.startswith("/")
                or any(ord(c) < 32 for c in fsroot + point)
                or str(Path(point)) != point or ".." in Path(point).parts):
            raise ValueError("Unsupported mount path")
        fs = fields[separator + 1]
        if not re.fullmatch(r"[A-Za-z0-9_.+-]{1,64}", fs):
            raise ValueError("Invalid filesystem type")
        ids.add(mid)
        records.append({"mount_id": mid, "parent_id": parent, "device": device,
                        "filesystem_root": fsroot, "mountpoint": point,
                        "filesystem": fs, "read_only": "ro" in opts.split(",")})
    if not any(row["mountpoint"] == "/" for row in records):
        raise ValueError("Root mount missing")
    return records


def covering_mount(records, path, device):
    """Choose a visible mount conservatively; stacked mounts are ambiguous."""
    path = Path(path)
    candidates = [row for row in records if row["device"] == device
                  and path.is_relative_to(Path(row["mountpoint"]))]
    if not candidates:
        raise ValueError("No matching storage mount")
    longest = max(len(Path(row["mountpoint"]).parts) for row in candidates)
    matches = [row for row in candidates if len(Path(row["mountpoint"]).parts) == longest]
    if len(matches) != 1:
        raise ValueError("Ambiguous storage mount")
    return dict(matches[0])


def path_storage(records, path):
    path = Path(path)
    try:
        resolved = path.resolve(strict=True)
    except FileNotFoundError:
        return {"status": "missing"}
    info = resolved.stat()
    device = f"{os.major(info.st_dev)}:{os.minor(info.st_dev)}"
    try:
        selected = covering_mount(records, resolved, device)
    except ValueError:
        return {"status": "ambiguous"}
    return {"status": "observed", **selected}


def tool_available(name):
    if name not in TOOLS:
        raise ValueError("Unknown snapshot tool")
    try:
        path = (Path("/usr/bin") / name).resolve(strict=True)
        info = path.stat()
    except FileNotFoundError:
        return False
    return (path.parent == Path("/usr/bin") and stat.S_ISREG(info.st_mode)
            and info.st_uid == 0 and not info.st_mode & 0o022
            and bool(info.st_mode & 0o111))


def summarize(storage, tools):
    system = [storage[path] for path in SYSTEM_PATHS if path in storage
              and storage[path]["status"] == "observed"]
    devices = {row["device"] for row in system}
    mounts = {row["mount_id"] for row in system}
    required = ("/", "/usr", "/etc", "/var", "/var/lib/pacman", "/boot")
    problems = []
    if any(storage[path]["status"] != "observed" for path in required):
        problems.append("required-path-not-observed")
    if len(devices) > 1:
        problems.append("multiple-system-devices")
    if len(mounts) > 1:
        problems.append("multiple-system-mounts")
    for path in ("journal", "guardian"):
        row = storage[path]
        if row["status"] != "observed":
            problems.append(path + "-storage-not-observed")
        elif row["device"] in devices:
            problems.append(path + "-shares-system-device")
    filesystems = sorted({row["filesystem"] for row in system})
    candidates = []
    if "btrfs" in filesystems and tools["btrfs"]:
        candidates.append("btrfs-review")
    if "zfs" in filesystems and tools["zfs"]:
        candidates.append("zfs-review")
    if tools["lvs"] and tools["lvcreate"]:
        candidates.append("lvm-topology-review")
    return {"system_filesystems": filesystems, "system_mount_count": len(mounts),
            "system_device_count": len(devices), "candidate_review": candidates,
            "warnings": problems, "snapshot_verified": False,
            "restore_verified": False, "authorization_to_execute": False}


def inspect_storage(root, guardian, *, confirm):
    """A trusted controller admits a single bounded local diagnostic."""
    root = Path(root)
    with managed_operation(root, guardian, approval_action=ACTION) as check:
        scope = "apps-storage:mountinfo:fixed-system-paths:read-only"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit storage inspection confirmation required")
        check()
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        raw = mountinfo()
        records = parse_mountinfo(raw)
        paths = {path: Path(path) for path in SYSTEM_PATHS}
        manager = root.parents[3]
        journal = manager / "developer-app-journal"
        _canonical(manager, True)
        if os.path.lexists(journal):
            _canonical(journal, True)
        paths.update(journal=journal if os.path.lexists(journal) else manager,
                     guardian=guardian.path.parent, foundation=root)
        storage = {}
        for label, path in paths.items():
            check()
            storage[label] = path_storage(records, path)
        tools = {name: tool_available(name) for name in TOOLS}
        check()
        if mountinfo() != raw:
            raise PermissionError("Mount table changed during diagnostic")
        evidence = {"version": 1, "kind": "package-storage-diagnostic",
                    "mountinfo_sha256": digest(raw), "storage": storage,
                    "tools": tools, "read_only": True, "network": "disabled",
                    "journal_exists": os.path.lexists(journal),
                    "coverage_complete": False,
                    **summarize(storage, tools)}
        check()
        return {**evidence, "diagnostic_sha256": digest(encoded(evidence))}
