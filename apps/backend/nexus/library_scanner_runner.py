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
