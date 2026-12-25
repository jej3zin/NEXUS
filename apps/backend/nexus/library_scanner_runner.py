"""Build an offline scanner service plan; execution and attestation are separate."""
from pathlib import Path
from .library_scanner_limits import ScannerLimits

def build_command(limits: ScannerLimits):
    if type(limits) is not ScannerLimits:
        raise ValueError("Validated limits required")
    # Fixed paths inside the future isolated service, never user-controlled arguments.
    return (
        "/usr/bin/systemd-run","--user","--wait","--collect","--quiet",
        "--property=NoNewPrivileges=yes",
        "--property=PrivateNetwork=yes",
        "--property=RestrictAddressFamilies=AF_UNIX",
        "--property=ProtectSystem=strict",
        "--property=ProtectHome=yes",
        "--property=PrivateDevices=yes",
        "--property=PrivateTmp=yes",
        "--property=TasksMax=16",
        f"--property=MemoryMax={limits.memory_bytes}",
        f"--property=CPUQuota={limits.cpu_percent}%",
        f"--property=RuntimeMaxSec={limits.timeout_seconds}",
        "--property=KillMode=control-group",
        "--property=TimeoutStopSec=5",
        "--property=UMask=0077",
        "--",
        "/usr/bin/clamscan",
        "--no-summary",
        "--alert-exceeds-max=yes",
        f"--max-filesize={limits.max_file_bytes}",
        f"--max-scansize={limits.max_expanded_bytes}",
        f"--max-recursion={limits.max_archive_depth}",
        f"--max-files={limits.max_archive_files}",
        "/run/nexus-scanner/input",
    )

def build_isolated_command(limits: ScannerLimits, unit: str):
    """Candidate stdin-based runner; requires physical qualification before use."""
    import re
    if type(limits) is not ScannerLimits:
        raise ValueError("Validated limits required")
    if not isinstance(unit, str) or not re.fullmatch(r"nexus-scan-[0-9a-f]{32}\.service", unit):
        raise ValueError("Invalid unit name")
    return (
        "/usr/bin/systemd-run", "--user", "--wait", "--pipe", "--collect",
        "--unit=" + unit,
        "--property=NoNewPrivileges=yes",
        "--property=TasksMax=32",
        f"--property=MemoryMax={limits.memory_bytes}",
        f"--property=CPUQuota={limits.cpu_percent}%",
        f"--property=RuntimeMaxSec={limits.timeout_seconds}",
        "--property=KillMode=control-group",
        "--property=TimeoutStopSec=5",
        "--property=UMask=0077",
        "--",
        "/usr/bin/bwrap", "--unshare-all", "--die-with-parent",
        "--new-session", "--clearenv",
        "--setenv", "PATH", "/usr/bin",
        "--setenv", "HOME", "/tmp",
        "--setenv", "LC_ALL", "C",
        "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib", "/lib64",
        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
        "--ro-bind", "/etc/clamav/certs", "/etc/clamav/certs",
        "--ro-bind", "/var/lib/clamav", "/signatures",
        "/usr/bin/clamscan", "--database=/signatures",
        "--alert-exceeds-max=yes",
        f"--max-filesize={limits.max_file_bytes}",
        f"--max-scansize={limits.max_expanded_bytes}",
        f"--max-recursion={limits.max_archive_depth}",
        f"--max-files={limits.max_archive_files}",
        "-",
    )


def build_pinned_command(limits, unit, snapshot, *, verify=False):
    """Bind only sealed descriptors, never the live signature directory."""
    import re
    from .library_scanner_signatures import NAMES, SignatureSnapshot
    if type(snapshot) is not SignatureSnapshot or len(snapshot.versions) != 3:
        raise ValueError("Signature snapshot required")
    expected = []
    for name, version in zip(NAMES, snapshot.versions):
        if not re.fullmatch(r"[1-9][0-9]{0,9}", version):
            raise ValueError("Invalid version")
        expected.extend((name + ".cvd", name + "-" + version + ".cvd.sign"))
    if tuple(name for name, _ in snapshot.bindings) != tuple(expected):
        raise ValueError("Invalid signature bindings")
    base = build_isolated_command(limits, unit)
    index = base.index("/var/lib/clamav") - 1
    command = list(base[:index]) + ["--dir", "/signatures"]
    for name, path in snapshot.bindings:
        if not re.fullmatch(r"/proc/[1-9][0-9]*/fd/[0-9]+", path):
            raise ValueError("Invalid descriptor path")
        command.extend(("--ro-bind", path, "/signatures/" + name))
    if verify:
        # Fixed program and filenames; no user-controlled shell text.
        command.extend(("/usr/bin/bash", "-ec",
                        "/usr/bin/sigtool --info /signatures/main.cvd </dev/null; "
                        "/usr/bin/sigtool --info /signatures/daily.cvd </dev/null; "
                        "/usr/bin/sigtool --info /signatures/bytecode.cvd </dev/null"))
    else:
        command.extend(base[index + 3:])
    return tuple(command)
