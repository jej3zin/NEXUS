"""Fail-closed Linux sandbox for explicitly approved, fixed tasks."""
import os
import fcntl
import stat
from contextlib import contextmanager
import subprocess
import tempfile
from pathlib import Path

# Repository configuration is untrusted, including fsmonitor and hooks.
GIT_PREFIX = ("/usr/bin/git", "--no-pager", "-c", "core.hooksPath=/dev/null",
              "-c", "core.fsmonitor=false", "-c", "protocol.allow=never")
TASKS = {
    "git-branches": [*GIT_PREFIX, "branch", "--list"],
    "git-log": [*GIT_PREFIX, "log", "-n", "30", "--oneline"],
    "git-diff": [*GIT_PREFIX, "diff", "--no-ext-diff", "--no-textconv"],
    "python-tests": ["/usr/bin/python", "-m", "unittest", "discover"],
    "git-status": [*GIT_PREFIX, "--no-optional-locks", "status", "--porcelain"],
}


@contextmanager
def workspace_lock(root: Path):
    """Serialize API tasks and human controller commands across processes."""
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Invalid workspace root")
    # The root is private Foundation storage, not a repository mount.
    info = root.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Unsafe workspace root")
    fd = os.open(root / ".controller-lock",
                 os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise PermissionError("Unsafe workspace lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Another developer operation is running") from error
        yield
    finally:
        os.close(fd)


def run_task(workspace: Path, root: Path, task: str, guardian, confirmed: bool):
    if task not in TASKS:
        raise ValueError("Unknown task")
    if confirmed is not True:
        raise PermissionError("Explicit approval and registered task required")
    guardian.require("developer.execute")
    if root.is_symlink() or workspace.is_symlink():
        raise ValueError("Symlink workspace not allowed")
    root = root.resolve(strict=True)
    workspace = workspace.resolve(strict=True)
    if workspace == root or not workspace.is_relative_to(root) or not workspace.is_dir():
        raise ValueError("Workspace outside authorized root")
    with workspace_lock(root):
        return run_isolated(workspace, root, TASKS[task], guardian, confirmed)


def run_isolated(workspace: Path, root: Path, argv: list[str], guardian, confirmed: bool, *, write=False, output_dir=None):
    if confirmed is not True:
        raise PermissionError("Explicit approval and registered task required")
    guardian.require("developer.execute")
    if root.is_symlink() or workspace.is_symlink():
        raise ValueError("Symlink workspace not allowed")
    root = root.resolve(strict=True)
    workspace = workspace.resolve(strict=True)
    if workspace == root or not workspace.is_relative_to(root) or not workspace.is_dir():
        raise ValueError("Workspace outside authorized root")
    command = ["/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
               "--cap-drop", "ALL", "--clearenv", "--setenv", "PATH", "/usr/bin",
               "--setenv", "HOME", "/tmp", "--setenv", "GIT_CONFIG_NOSYSTEM", "1", "--setenv", "GIT_CONFIG_GLOBAL", "/dev/null", "--ro-bind", "/usr", "/usr",
               "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
               "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
               "--tmpfs", "/tmp", "--bind" if write else "--ro-bind", str(workspace), "/workspace",
               "--chdir", "/workspace", "/usr/bin/prlimit", "--as=1073741824",
               "--cpu=30", "--fsize=16777216", "--nofile=128", "--", *argv]
    if output_dir is not None:
        if output_dir.is_symlink() or not output_dir.is_dir():
            raise ValueError("Invalid artifact directory")
        index = command.index("--chdir")
        command[index:index] = ["--bind", str(output_dir.resolve(strict=True)), "/out"]
    epoch = guardian.epoch
    with tempfile.TemporaryFile() as output:
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output,
                              stderr=subprocess.STDOUT, env={"PATH":"/usr/bin"},
                              start_new_session=True) as process:
            import time
            deadline = time.monotonic() + 60
            try:
                while process.poll() is None:
                    guardian.require("developer.execute")
                    if guardian.epoch != epoch or time.monotonic() >= deadline:
                        raise RuntimeError("Execution interrupted")
                    if os.fstat(output.fileno()).st_size > 1048576:
                        raise RuntimeError("Output limit exceeded")
                    time.sleep(0.1)
            finally:
                if process.poll() is None:
                    import signal
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
            guardian.require("developer.execute")
            if guardian.epoch != epoch:
                raise RuntimeError("Execution interrupted")
            if os.fstat(output.fileno()).st_size > 1048576:
                raise RuntimeError("Output limit exceeded")
            output.seek(0)
            return {"exit_code": process.returncode, "log": output.read(1048576).decode("utf-8", errors="replace")}
