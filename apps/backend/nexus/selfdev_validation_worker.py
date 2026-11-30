"""Fixed-command Linux worker for separately provisioned disposable snapshots.

The rootfs must be a trusted, credential-free runtime image. Never pass the
active checkout or home directory as a workspace. This worker is not an agent
API, provisioning mechanism, or evidence of successful sandbox isolation.
"""
from pathlib import Path
import os
import stat
import subprocess

from nexus.selfdev_validation_plan import CHECKS

BWRAP = "/usr/bin/bwrap"
PRLIMIT = "/usr/bin/prlimit"
ACTION = "selfdev.startup.worker"


def _directory(value):
    path = Path(value)
    if not path.is_absolute() or path == Path("/") or path.resolve(strict=True) != path:
        raise ValueError("Expected canonical absolute directory")
    if not path.is_dir():
        raise ValueError("Expected directory")
    return path


def build_command(name, *, rootfs, workspace):
    check = next((item for item in CHECKS if item.name == name), None)
    if check is None:
        raise ValueError("Unknown validation check")
    rootfs, workspace = _directory(rootfs), _directory(workspace)
    if rootfs == workspace or rootfs in workspace.parents or workspace in rootfs.parents:
        raise ValueError("Runtime and workspace must be separate")
    meta = workspace.stat()
    if meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise PermissionError("Private workspace required")
    for target in ("workspace", "tmp", "proc", "dev"):
        if not stat.S_ISDIR((rootfs / target).lstat().st_mode):
            raise ValueError("Runtime mountpoint must be a real directory")
    return [PRLIMIT, "--core=0:0", "--nofile=256:256", "--fsize=536870912:536870912",
            f"--cpu={check.timeout_seconds}:{check.timeout_seconds}", "--", BWRAP,
            "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent",
            "--new-session", "--cap-drop", "ALL", "--clearenv",
            "--ro-bind", str(rootfs), "/", "--bind", str(workspace), "/workspace",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/bin:/bin",
            "--setenv", "CARGO_HOME", "/workspace/.cargo-cache",
            "--setenv", "CARGO_NET_OFFLINE", "true", "--setenv", "CI", "true",
            "--chdir", "/workspace/" + check.cwd, "--", *check.argv]


def run_check(name, *, rootfs, workspace, guardian):
    """No fallback to unsandboxed execution. Limits are per process, not cgroups."""
    if os.getuid() == 0 or os.geteuid() != os.getuid():
        raise PermissionError("Unprivileged worker identity required")
    guardian.require(ACTION)
    argv = build_command(name, rootfs=rootfs, workspace=workspace)
    check = next(item for item in CHECKS if item.name == name)
    if not all(os.access(path, os.X_OK) for path in (BWRAP, PRLIMIT)):
        return "unavailable"
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin"},
                                cwd="/", timeout=check.timeout_seconds, check=False,
                                start_new_session=True)
    except subprocess.TimeoutExpired:
        return "timeout"
    except OSError:
        return "unavailable"
    guardian.require(ACTION)
    return "passed" if result.returncode == 0 else "failed"
