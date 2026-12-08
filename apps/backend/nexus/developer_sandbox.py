"""Trusted Developer sandbox. Fixed read-only tasks, no shell or network."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time
from uuid import uuid4

from nexus.developer_access import managed_operation
from nexus.developer import DeveloperStore
from nexus.guardian_storage import _canonical
from nexus.guardian import Decision

ACTION = "developer.task.run"
NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
SHA = re.compile(r"[0-9a-f]{40}")
GIT = ("/usr/bin/git", "--no-pager", "--no-replace-objects",
       "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
       "-c", "protocol.allow=never")
TASKS = {
    "git-branches": (*GIT, "branch", "--list"),
    "git-log": (*GIT, "log", "-n", "30", "--oneline"),
    "git-diff": (*GIT, "diff", "--no-ext-diff", "--no-textconv"),
    "git-status": (*GIT, "--no-optional-locks", "status", "--porcelain"),
    "python-tests": ("/usr/bin/python", "-m", "unittest", "discover"),
}
STATUS = (*GIT, "--no-optional-locks", "status", "--porcelain", "--untracked-files=all", "--ignored=matching")
HEAD = (*GIT, "rev-parse", "--verify", "HEAD^{commit}")
MAX_OUTPUT = 1048576
ARTIFACT_FILE_LIMIT = 16 * 1024**2
TIMEOUT = 60


def file_size_limit(*, artifact=False):
    return ARTIFACT_FILE_LIMIT if artifact else MAX_OUTPUT


@contextmanager
def workspace_lock(root):
    _canonical(root, True)
    fd = os.open(root / ".controller-lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise PermissionError("Unsafe Developer lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def sandbox_command(workspace, argv):
    # Internal only: callers must supply a fixed tuple from this module.
    if argv not in (*TASKS.values(), STATUS, HEAD):
        raise PermissionError("Unregistered Developer command")
    _canonical(workspace, True)
    _canonical(workspace / ".git", True)
    # A linked Git worktree or alternates could escape the admitted tree.
    for name in ("commondir", "objects/info/alternates", "objects/info/http-alternates"):
        if os.path.lexists(workspace / ".git" / name):
            raise PermissionError("External Git storage not supported")
    # Reject nested mounts before recursive bind; do not expose a host
    # mount inadvertently placed inside the selected workspace.
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        encoded = line.split()[4]
        mount = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), encoded))
        if mount == workspace or mount.is_relative_to(workspace):
            raise PermissionError("Mounted Developer workspace not supported")
    return ("/usr/bin/bwrap", "--unshare-all", "--die-with-parent",
            "--new-session", "--cap-drop", "ALL", "--clearenv",
            "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp",
            "--setenv", "LC_ALL", "C", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
            "--setenv", "GIT_CONFIG_NOSYSTEM", "1", "--setenv", "GIT_CONFIG_GLOBAL", "/dev/null",
            "--setenv", "GIT_NO_LAZY_FETCH", "1", "--setenv", "GIT_ALLOW_PROTOCOL", "",
            "--setenv", "GIT_OPTIONAL_LOCKS", "0",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
            "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--ro-bind", str(workspace), "/workspace", "--chdir", "/workspace",
            "/usr/bin/prlimit", "--as=1073741824", "--cpu=30", f"--fsize={file_size_limit()}",
            "--nofile=128", "--core=0", "--nproc=64", "--", *argv)


def _systemctl(*args):
    return subprocess.run(["/usr/bin/systemctl", "--user", *args], check=True,
                          capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)


def _execute(workspace, argv, check, deadline):
    return _execute_command(sandbox_command(workspace, argv), workspace.parent, check, deadline)


def _execute_command(command, output_parent, check, deadline, *, artifact=False):
    """Internal fixed-command adapter; never expose argv to external callers."""
    file_limit = file_size_limit(artifact=artifact)
    # Refuse inconsistent limits before launching a transient service.
    # Only inspect the trusted prlimit options, not the payload argv.
    try:
        start = command.index("/usr/bin/prlimit")
        end = command.index("--", start + 1)
    except ValueError as exc:
        raise ValueError("Missing Developer resource boundary") from exc
    sizes = [arg for arg in command[start + 1:end] if arg.startswith("--fsize=")]
    if sizes != [f"--fsize={file_limit}"]:
        raise ValueError("Developer file size limits do not match")
    unit = "nexus-developer-" + uuid4().hex + ".service"
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Developer deadline exceeded")
    with tempfile.TemporaryDirectory(prefix="nexus-developer-", dir=output_parent) as temporary:
        output = Path(temporary) / "output"
        fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        check()
        try:
            subprocess.run(["/usr/bin/systemd-run", "--user", "--unit=" + unit,
                "--property=Type=exec", "--property=RemainAfterExit=yes",
                "--property=KillMode=control-group", "--property=TimeoutStopSec=3s",
                "--property=MemoryMax=1G", "--property=CPUQuota=100%",
                "--property=TasksMax=64", "--property=LimitCORE=0",
                "--property=LimitFSIZE=" + str(file_limit), "--property=LimitNOFILE=128",
                "--property=RuntimeMaxSec=" + str(max(1, int(remaining))) + "s",
                "--property=UMask=0077", "--property=NoNewPrivileges=yes",
                "--property=StandardOutput=append:" + str(output),
                "--property=StandardError=inherit", "--", *command],
                check=True, timeout=min(10, remaining), stdin=subprocess.DEVNULL,
                capture_output=True)
            while True:
                check()
                if time.monotonic() >= deadline:
                    raise TimeoutError("Developer deadline exceeded")
                if output.stat().st_size > MAX_OUTPUT:
                    raise RuntimeError("Developer output limit exceeded")
                result = _systemctl("show", unit, "--property=ActiveState,SubState,Result,ExecMainStatus")
                check()
                if time.monotonic() >= deadline:
                    raise TimeoutError("Developer deadline exceeded")
                fields = {}
                expected_fields = {"ActiveState", "SubState", "Result", "ExecMainStatus"}
                for line in result.stdout.splitlines():
                    key, sep, value = line.partition("=")
                    if not sep or key not in expected_fields or key in fields:
                        raise RuntimeError("Ambiguous Developer sandbox state")
                    fields[key] = value
                if set(fields) != expected_fields:
                    raise RuntimeError("Incomplete Developer sandbox state")
                if fields.get("ActiveState") == "active" and fields.get("SubState") == "exited":
                    if fields.get("Result") != "success" or fields.get("ExecMainStatus") != "0":
                        raise RuntimeError("Developer sandbox status inconsistent")
                    code = 0
                    break
                if fields.get("ActiveState") == "failed":
                    if fields.get("Result") != "exit-code":
                        raise RuntimeError("Developer sandbox failed")
                    code = int(fields["ExecMainStatus"])
                    if not 1 <= code <= 255:
                        raise RuntimeError("Invalid exit status")
                    break
                if fields.get("ActiveState") not in {"active", "activating"}:
                    raise RuntimeError("Unexpected Developer sandbox state")
                time.sleep(0.1)
        finally:
            # Stop the whole cgroup, including surviving descendants.
            _systemctl("stop", unit)
        check()
        if time.monotonic() >= deadline:
            raise TimeoutError("Developer deadline exceeded")
        with output.open("rb") as stream:
            raw = stream.read(MAX_OUTPUT + 1)
        if len(raw) > MAX_OUTPUT:
            raise RuntimeError("Developer output limit exceeded")
        check()
        if time.monotonic() >= deadline:
            raise TimeoutError("Developer deadline exceeded")
        return {"exit_code": code, "log": raw.decode("utf-8", errors="replace")}


def positive_unittest_count(log):
    matches = re.findall(r"(?m)^Ran ([0-9]{1,9}) tests? in [0-9.]+s\s*$", log)
    return len(matches) == 1 and int(matches[0]) > 0


def run_task(root, guardian, workspace_name, task, expected_head, *, confirm):
    """Trusted human controller only; confirm is not a client-supplied boolean.

    Fixed read-only execution, not approval to install, edit or merge.
    """
    if (not isinstance(workspace_name, str) or not NAME.fullmatch(workspace_name)
            or task not in TASKS or not isinstance(expected_head, str) or not SHA.fullmatch(expected_head)):
        raise ValueError("Invalid Developer task identity")
    root = Path(root)
    workspaces = root / "workspaces"
    workspace = workspaces / workspace_name
    with managed_operation(root, guardian) as check, workspace_lock(workspaces):
        meta = _canonical(workspace, True)
        identity = (meta.st_dev, meta.st_ino)

        def verify():
            check()
            with guardian.lock:
                if guardian.policy.evaluate(ACTION) != Decision.APPROVAL_REQUIRED:
                    raise PermissionError("Developer task approval policy changed")
                info = _canonical(workspace, True)
                if (info.st_dev, info.st_ino) != identity:
                    raise PermissionError("Developer workspace replaced")

        scope = f"{task}:{workspace_name}:{expected_head}"
        verify()
        if confirm(scope) is not True:
            raise PermissionError("Explicit Developer task confirmation required")
        verify()
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        verify()
        deadline = time.monotonic() + TIMEOUT

        def execute(argv):
            verify()
            result = _execute(workspace, argv, verify, deadline)
            verify()
            return result

        def revision(clean=False):
            if clean:
                status = execute(STATUS)
                if status["exit_code"] or status["log"].strip():
                    raise ValueError("Recorded tests require clean workspace")
            result = execute(HEAD)
            value = result["log"].strip()
            if result["exit_code"] or not SHA.fullmatch(value):
                raise ValueError("Invalid Developer commit identity")
            return value

        if revision(clean=task == "python-tests") != expected_head:
            raise PermissionError("Developer commit changed")
        if task != "python-tests":
            result = execute(TASKS[task])
            if revision() != expected_head:
                raise PermissionError("Developer commit changed")
            return result
        store = DeveloperStore(root / "nexus.db")
        key = store.begin_test_run(workspace_name, expected_head)
        start = time.monotonic()
        elapsed = lambda: int((time.monotonic() - start) * 1000)
        try:
            result = execute(TASKS[task])
            try:
                head = revision(clean=True)
            except ValueError:
                head = None
            verify()
            if head != expected_head:
                store.finish_test_run(key, "source_changed", elapsed())
                return {"run_id": key, "state": "source_changed"}
            if result["exit_code"] == 0 and not positive_unittest_count(result["log"]):
                store.finish_test_run(key, "interrupted", elapsed())
                return {"run_id": key, "state": "interrupted"}
            state = "passed" if result["exit_code"] == 0 else "failed"
            log = result["log"].encode("utf-8")[:MAX_OUTPUT].decode("utf-8", errors="ignore")
            store.finish_test_run(key, state, elapsed(), result["exit_code"], log)
            return {"run_id": key, "commit_sha": expected_head, "state": state,
                    "exit_code": result["exit_code"], "log": log}
        except BaseException:
            store.finish_test_run(key, "interrupted", elapsed())
            raise
