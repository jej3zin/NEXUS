#!/usr/bin/env python3
"""Probe isolation and system toolchain without running candidate code."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SYSTEM_TOOLS = ("uv", "node", "npm", "cargo", "rustc", "python",
                "tauri-driver", "xvfb-run", "xauth", "WebKitWebDriver")


def sandbox_prefix(bwrap):
    return [
        bwrap, "--unshare-all", "--die-with-parent", "--new-session",
        "--clearenv", "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib", "/lib64", "--proc", "/proc",
        "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/home",
        "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/home",
        "--setenv", "CARGO_NET_OFFLINE", "true",
        "--setenv", "UV_OFFLINE", "1", "--setenv", "npm_config_offline", "true",
    ]


def run_probe(command):
    return subprocess.run(command, capture_output=True, text=True, timeout=20,
                          stdin=subprocess.DEVNULL)


def probe(*, toolchain=False):
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return {"ready": False, "reason": "bubblewrap_missing"}
    if os.getuid() == 0:
        return {"ready": False, "reason": "root_not_supported"}
    with tempfile.TemporaryDirectory() as directory:
        secret = Path(directory) / "host-only"
        secret.write_text("probe")
        command = sandbox_prefix(bwrap) + [
            "/usr/bin/python3", "-I", "-c",
            "import os,sys; assert not os.path.exists(sys.argv[1]); "
            "assert os.readlink('/proc/self/ns/net') != sys.argv[2]; "
            "assert not os.path.exists('/run/user'); "
            "assert not os.path.exists(sys.argv[3])",
            str(secret), os.readlink("/proc/self/ns/net"), str(Path.home()),
        ]
        try:
            result = run_probe(command)
        except (OSError, subprocess.SubprocessError):
            return {"ready": False, "reason": "probe_execution_failed"}
        if result.returncode:
            return {"ready": False, "reason": "isolation_probe_failed",
                    "returncode": result.returncode, "diagnostic": result.stderr[-2000:]}
        if not toolchain:
            return {"ready": True, "reason": "probe_passed", "returncode": 0}
        command = sandbox_prefix(bwrap) + [
            "/usr/bin/python3", "-I", "-c",
            "import json,shutil,subprocess,sys; "
            "missing=[name for name in sys.argv[1:] if not shutil.which(name)]; "
            "python=shutil.which('python'); "
            "missing += ['python:selenium'] if python and subprocess.run("
            "[python,'-I','-c','import selenium'],capture_output=True,timeout=5).returncode else []; "
            "print(json.dumps(missing))", *SYSTEM_TOOLS,
        ]
        try:
            result = run_probe(command)
            if result.returncode:
                raise ValueError("Toolchain probe failed")
            missing = json.loads(result.stdout)
            if (not isinstance(missing, list)
                    or any(item not in (*SYSTEM_TOOLS, "python:selenium") for item in missing)):
                raise ValueError("Invalid toolchain probe output")
        except (OSError, ValueError, subprocess.SubprocessError):
            return {"ready": False, "reason": "toolchain_probe_failed"}
        return {"ready": not missing,
                "reason": "system_tools_present" if not missing else "system_tools_missing",
                "missing": missing, "dependency_cache_verified": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--toolchain", action="store_true")
    args = parser.parse_args()
    result = probe(toolchain=args.toolchain)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ready"] else 1)
