"""Fail-closed Linux sandbox for explicitly approved, fixed tasks."""
import os
import subprocess
import tempfile
from pathlib import Path

TASKS = {"git-branches": ["/usr/bin/git", "--no-pager", "branch", "--list"],
         "git-log": ["/usr/bin/git", "--no-pager", "log", "-n", "30", "--oneline"],
         "git-diff": ["/usr/bin/git", "--no-pager", "diff", "--no-ext-diff", "--no-textconv"],"python-tests": ["/usr/bin/python", "-m", "unittest", "discover"],
         "git-status": ["/usr/bin/git", "--no-optional-locks", "status", "--porcelain"]}

def run_task(workspace: Path, root: Path, task: str, guardian, confirmed: bool):
    if confirmed is not True or task not in TASKS:
        raise PermissionError("Explicit approval and registered task required")
    guardian.require("developer.execute")
    root = root.resolve(strict=True)
    workspace = workspace.resolve(strict=True)
    if workspace == root or not workspace.is_relative_to(root) or not workspace.is_dir():
        raise ValueError("Workspace outside authorized root")
    command = ["/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
               "--cap-drop", "ALL", "--clearenv", "--setenv", "PATH", "/usr/bin",
               "--setenv", "HOME", "/tmp", "--setenv", "GIT_CONFIG_NOSYSTEM", "1", "--setenv", "GIT_CONFIG_GLOBAL", "/dev/null", "--ro-bind", "/usr", "/usr",
               "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
               "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
               "--tmpfs", "/tmp", "--ro-bind", str(workspace), "/workspace",
               "--chdir", "/workspace", "/usr/bin/prlimit", "--as=1073741824",
               "--cpu=30", "--fsize=1048576", "--nofile=128", "--", *TASKS[task]]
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
            output.seek(0)
            return {"exit_code": process.returncode, "log": output.read(1048576).decode("utf-8", errors="replace")}
