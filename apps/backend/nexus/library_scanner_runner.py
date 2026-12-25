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
        "--heuristic-alerts=yes",
        "--alert-encrypted=yes",
        "--alert-broken=yes",
        "--alert-exceeds-max=yes",
        f"--max-filesize={limits.max_file_bytes}",
        f"--max-scansize={limits.max_expanded_bytes}",
        f"--max-recursion={limits.max_archive_depth}",
        f"--max-files={limits.max_archive_files}",
        "-",
    )


def build_pinned_command(limits, unit, snapshot, *, verify=False, input_size=0,
                         input_digest=None):
    """Transport sealed bytes over stdin; bind service-owned descriptors."""
    import json
    import re
    from .library_scanner_transport import describe, RECEIVER, EMPTY_SHA256, MAX_INPUT

    records = describe(snapshot)
    if input_digest is None:
        input_digest = EMPTY_SHA256
    if (type(input_size) is not int or not 0 <= input_size <= MAX_INPUT
            or not re.fullmatch(r"[0-9a-f]{64}", input_digest)
            or (verify and (input_size != 0 or input_digest != EMPTY_SHA256))):
        raise ValueError("Invalid transport candidate")
    base = build_isolated_command(limits, unit)
    index = base.index("/var/lib/clamav") - 1
    launcher = base.index("/usr/bin/bwrap")
    command = list(base[:launcher])
    command.extend(("/usr/bin/python3", "-I", "-S", "-c", RECEIVER,
                    json.dumps((records, snapshot.digest, input_size, input_digest),
                               separators=(",", ":"))))
    command.extend(base[launcher:index])
    command.extend(("--tmpfs", "/signatures", "--"))
    if verify:
        command.extend(("/usr/bin/bash", "-ec",
                        "/usr/bin/sigtool --info /signatures/main.cvd </dev/null; "
                        "/usr/bin/sigtool --info /signatures/daily.cvd </dev/null; "
                        "/usr/bin/sigtool --info /signatures/bytecode.cvd </dev/null"))
    else:
        command.extend(base[index + 3:])
    return tuple(command)
