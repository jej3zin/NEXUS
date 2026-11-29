#!/usr/bin/env python3
"""Probe isolation prerequisites without running candidate code."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def probe():
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return {"ready": False, "reason": "bubblewrap_missing"}
    if os.getuid() == 0:
        return {"ready": False, "reason": "root_not_supported"}
    with tempfile.TemporaryDirectory() as directory:
        secret = Path(directory) / "host-only"
        secret.write_text("probe")
        command = [
            bwrap, "--unshare-all", "--die-with-parent", "--new-session",
            "--clearenv", "--ro-bind", "/usr", "/usr",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib", "/lib64", "--proc", "/proc",
            "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/home",
            "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/home",
            "/usr/bin/python3", "-I", "-c",
            "import os,sys; assert not os.path.exists(sys.argv[1]); "
            "assert os.readlink('/proc/self/ns/net') != sys.argv[2]; "
            "assert not os.path.exists('/run/user'); "
            "assert not os.path.exists('/home/hamber/NEXUS')",
            str(secret), os.readlink("/proc/self/ns/net"),
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return {"ready": False, "reason": "probe_execution_failed"}
        return {"ready": result.returncode == 0,
                "reason": "probe_passed" if result.returncode == 0 else "isolation_probe_failed",
                "returncode": result.returncode,
                "diagnostic": result.stderr[-2000:]}


if __name__ == "__main__":
    result = probe()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ready"] else 1)
