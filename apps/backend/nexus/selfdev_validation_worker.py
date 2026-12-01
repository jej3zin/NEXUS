"""Fixed-command Linux worker for separately provisioned disposable snapshots.

The rootfs must be a trusted, credential-free runtime image. Never pass the
active checkout or home directory as a workspace. This worker is not an agent
API, provisioning mechanism, or evidence of successful sandbox isolation.
"""
from pathlib import Path
import os
import stat

from nexus.selfdev_process import ProcessReport, _supervise
from nexus.selfdev_dependency_preflight import missing_dependencies
from nexus.selfdev_worker_budget import require_worker_budget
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


def run_check_report(name, *, rootfs, workspace, guardian, cancelled=lambda: False):
    """Return bounded untrusted logs; never fall back to unsandboxed execution."""
    if os.getuid() == 0 or os.geteuid() != os.getuid():
        raise PermissionError("Unprivileged worker identity required")
    def authorize():
        guardian.require(ACTION)
    authorize()
    argv = build_command(name, rootfs=rootfs, workspace=workspace)
    check = next(item for item in CHECKS if item.name == name)
    if not all(os.access(path, os.X_OK) for path in (BWRAP, PRLIMIT)):
        return ProcessReport("unavailable")
    missing = missing_dependencies(name, rootfs=rootfs, workspace=workspace)
    if missing:
        return ProcessReport("unavailable", output=("Missing local prerequisites:\n" + "\n".join(missing)).encode("utf-8"))
    def authorize_budgeted():
        authorize()
        require_worker_budget()
    try:
        authorize_budgeted()
    except PermissionError:
        return ProcessReport("unavailable", output=b"Dedicated worker resource limits unavailable")
    return _supervise(argv, timeout=check.timeout_seconds, authorize=authorize_budgeted, cancelled=cancelled)


def run_check(name, *, rootfs, workspace, guardian, cancelled=lambda: False):
    """Compatibility outcome-only entry point using the same supervisor."""
    return run_check_report(name, rootfs=rootfs, workspace=workspace, guardian=guardian,
                            cancelled=cancelled).outcome
