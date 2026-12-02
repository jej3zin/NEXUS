"""Fixed Bubblewrap diagnostic. Candidate code is never an input."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

CHECKS = (
    "network_namespace", "no_external_interface", "readonly_system",
    "host_marker_hidden", "session_socket_hidden", "environment_cleared",
)
_GUEST = """
import json
import os
import socket
import sys

marker, host_network = sys.argv[1:]
checks = {
    "network_namespace": os.readlink("/proc/self/ns/net") != host_network,
    "no_external_interface": all(name == "lo" for _, name in socket.if_nameindex()),
    "readonly_system": bool(os.statvfs("/usr").f_flag & os.ST_RDONLY),
    "host_marker_hidden": not os.path.exists(marker),
    "session_socket_hidden": not os.path.exists("/run/user"),
    "environment_cleared": "NEXUS_ISOLATION_FIXTURE" not in os.environ,
}
print(json.dumps(checks))
"""


def _result(reason, checks=None):
    return {"available": reason == "verified", "reason": reason,
            "checks": checks if checks is not None else {name: None for name in CHECKS}}


def isolation_diagnostics():
    bwrap = shutil.which("bwrap", path="/usr/bin:/bin")
    if not bwrap:
        return _result("bubblewrap_missing")
    python = "/usr/bin/python3"
    if not Path(python).is_file():
        return _result("system_python_missing")
    args = [
        bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
        "--clearenv", "--ro-bind", "/usr", "/usr", "--proc", "/proc",
        "--dev", "/dev", "--tmpfs", "/tmp", "--chdir", "/tmp",
    ]
    for path in ("/lib", "/lib64", "/bin"):
        candidate = Path(path)
        if candidate.is_symlink():
            args.extend(["--symlink", str(candidate.readlink()), path])
        elif candidate.is_dir():
            args.extend(["--ro-bind", path, path])

    try:
        host_network = os.readlink("/proc/self/ns/net")
        with TemporaryDirectory(prefix="nexus-isolation-") as folder:
            marker = Path(folder) / "synthetic-host-marker"
            marker.touch(mode=0o600)
            result = subprocess.run(
                [*args, "--", python, "-I", "-c", _GUEST, str(marker), host_network],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=False,
                env={"NEXUS_ISOLATION_FIXTURE": "synthetic"},
            )
    except subprocess.TimeoutExpired:
        return _result("probe_timed_out")
    except OSError:
        return _result("probe_unavailable")

    if result.returncode != 0:
        if b"uid map" in result.stderr.lower() or b"new namespace" in result.stderr.lower():
            return _result("user_namespace_unavailable")
        return _result("sandbox_start_failed")
    if len(result.stdout) > 1024:
        return _result("invalid_probe_output")
    try:
        checks = json.loads(result.stdout)
        if set(checks) != set(CHECKS) or any(type(checks[name]) is not bool for name in CHECKS):
            raise ValueError("Invalid guest checks")
    except (ValueError, TypeError):
        return _result("invalid_probe_output")
    return _result("verified" if all(checks.values()) else "guest_checks_failed", checks)


def isolated_probe() -> bool:
    return isolation_diagnostics()["available"]
