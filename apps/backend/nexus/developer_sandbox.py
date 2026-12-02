"""Fail-closed Linux sandbox for explicitly approved, fixed tasks."""
import os
import fcntl
import stat
import sqlite3
from contextlib import closing
from contextlib import contextmanager
from contextvars import ContextVar
import subprocess
import tempfile
import re
import time
from pathlib import Path

_OPERATION = ContextVar("developer_operation", default=None)

# Repository configuration is untrusted, including fsmonitor and hooks.
GIT_PREFIX = ("/usr/bin/git", "--no-pager", "--no-replace-objects", "-c", "core.hooksPath=/dev/null",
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


def run_task(workspace: Path, root: Path, task: str, guardian, confirmed: bool, *, store=None):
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
    with workspace_lock(root), operation_scope(guardian):
        if task == "python-tests":
            if store is None:
                raise PermissionError("Recorded test store required")
            return recorded_test(workspace, root, guardian, store, human_confirm=True)
        return run_isolated(workspace, root, TASKS[task], guardian, confirmed)


def guardian_ticket(guardian):
    """Read shared stop/resume state, not just the process-local epoch."""
    path = guardian.path
    marker = path.with_name(path.name + ".guardian-stop")
    if guardian.status()["stopped"] or os.path.lexists(marker):
        raise PermissionError("Guardian stopped")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.15)) as db, db:
        db.execute("BEGIN")
        state = db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone()
        if state != (0,):
            raise PermissionError("Guardian stopped or state unavailable")
        if db.execute("SELECT 1 FROM agent_availability WHERE enabled=0 AND "
                      "((kind='area' AND name='coding') OR (kind='agent' AND name='developer'))").fetchone():
            raise PermissionError("Developer agent or coding area disabled")
        availability = db.execute("SELECT revision FROM agent_availability_epoch WHERE agent='developer'").fetchone()
        revision = db.execute(
            "SELECT COALESCE(MAX(id), 0) FROM guardian_audit "
            "WHERE action IN ('guardian.stop', 'guardian.resume') AND decision='allow'"
        ).fetchone()[0]
    if guardian.status()["stopped"] or os.path.lexists(marker):
        raise PermissionError("Guardian stopped")
    return guardian.epoch, revision, availability[0] if availability else 0


@contextmanager
def operation_scope(guardian):
    """Keep the original ticket across every step, including human confirmation."""
    ticket = guardian_ticket(guardian)
    if _OPERATION.get() is not None:
        raise RuntimeError("Nested developer operation")
    token = _OPERATION.set(ticket)
    try:
        require_ticket(guardian, ticket)
        yield ticket
    finally:
        _OPERATION.reset(token)


def poll_ticket(guardian, ticket):
    """Read-only revocation check; no audit write on every poll."""
    bound = _OPERATION.get()
    if (bound is not None and ticket != bound) or guardian_ticket(guardian) != ticket:
        raise PermissionError("Guardian changed during operation")
    guardian.policy.require("developer.execute")


def require_ticket(guardian, ticket):
    poll_ticket(guardian, ticket)
    guardian.require("developer.execute")
    poll_ticket(guardian, ticket)


def run_isolated(workspace: Path, root: Path, argv: list[str], guardian, confirmed: bool, *, write=False, output_dir=None, input_bytes=None, operation_ticket=None):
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
               "--cpu=30", "--fsize=16777216", "--nofile=128", "--core=0", "--nproc=64", "--", *argv]
    if output_dir is not None:
        if output_dir.is_symlink() or not output_dir.is_dir():
            raise ValueError("Invalid artifact directory")
        index = command.index("--chdir")
        command[index:index] = ["--bind", str(output_dir.resolve(strict=True)), "/out"]
    ticket = operation_ticket if operation_ticket is not None else _OPERATION.get()
    if ticket is None:
        ticket = guardian_ticket(guardian)
    require_ticket(guardian, ticket)
    if input_bytes is not None and (not isinstance(input_bytes, bytes) or len(input_bytes) > 262144):
        raise ValueError("Invalid sandbox input")
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as source:
        if input_bytes is not None:
            source.write(input_bytes)
            source.seek(0)
        require_ticket(guardian, ticket)
        with subprocess.Popen(command, stdin=source if input_bytes is not None else subprocess.DEVNULL, stdout=output,
                              stderr=subprocess.STDOUT, env={"PATH":"/usr/bin"},
                              start_new_session=True) as process:
            import time
            deadline = time.monotonic() + 60
            try:
                while process.poll() is None:
                    poll_ticket(guardian, ticket)
                    if time.monotonic() >= deadline:
                        raise RuntimeError("Execution interrupted")
                    if os.fstat(output.fileno()).st_size > 1048576:
                        raise RuntimeError("Output limit exceeded")
                    time.sleep(0.1)
            finally:
                if process.poll() is None:
                    import signal
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
            require_ticket(guardian, ticket)
            if os.fstat(output.fileno()).st_size > 1048576:
                raise RuntimeError("Output limit exceeded")
            output.seek(0)
            return {"exit_code": process.returncode, "log": output.read(1048576).decode("utf-8", errors="replace")}


def positive_unittest_count(log):
    matches = re.findall(r"(?m)^Ran ([0-9]{1,9}) tests? in [0-9.]+s\s*$", log)
    return len(matches) == 1 and int(matches[0]) > 0


def recorded_test(workspace, root, guardian, store, *, human_confirm=False):
    """Record observed clean HEAD before/after a fixed test; not a snapshot attestation."""
    ticket = guardian_ticket(guardian)

    def git(*args):
        require_ticket(guardian, ticket)
        result = run_isolated(workspace, root, [*GIT_PREFIX, *args], guardian, True)
        require_ticket(guardian, ticket)
        if result["exit_code"] != 0:
            raise RuntimeError("Cannot inspect source revision")
        return result["log"].strip()

    def clean_head():
        if git("status", "--porcelain", "--untracked-files=all", "--ignored=matching"):
            raise ValueError("Recorded tests require a clean workspace, including ignored files")
        sha = git("rev-parse", "--verify", "HEAD^{commit}")
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError("Invalid source commit")
        return sha

    head = clean_head()
    require_ticket(guardian, ticket)
    if human_confirm:
        from nexus.developer_native_review import native_confirm
        scope = f"python-tests:{workspace.name}:{head}"
        native_confirm(root.parent, "NEXUS — execução de testes Python\n\n"
                       f"Workspace: {workspace.name}\nCommit: {head}\n\n"
                       "O código do projeto será executado no sandbox, sem rede, "
                       "com workspace somente leitura e tempo limitado. "
                       "Aprovar não instala dependências nem autoriza outras tarefas.",
                       lambda: poll_ticket(guardian, ticket), purpose="execution")
        require_ticket(guardian, ticket)
        if clean_head() != head:
            raise PermissionError("Source changed after confirmation")
        approval = guardian.approve("developer.test.run", scope)
        guardian.require("developer.test.run", scope=scope, approval=approval)
        require_ticket(guardian, ticket)
    key = store.begin_test_run(workspace.name, head)
    start = time.monotonic()
    elapsed = lambda: int((time.monotonic() - start) * 1000)
    try:
        result = run_isolated(workspace, root, TASKS["python-tests"], guardian, True)
        require_ticket(guardian, ticket)
        try:
            final_head = clean_head()
        except ValueError:
            final_head = None
        if final_head != head:
            store.finish_test_run(key, "source_changed", elapsed())
            return {"run_id": key, "commit_sha": head, "state": "source_changed"}
        require_ticket(guardian, ticket)
        # unittest exits zero even when discovery found no tests. Never label
        # that as passed. Project output itself is untrusted, not attestation.
        if result["exit_code"] == 0 and not positive_unittest_count(result["log"]):
            store.finish_test_run(key, "interrupted", elapsed())
            return {"run_id": key, "commit_sha": head, "state": "interrupted",
                    "reason": "No positive unittest count observed"}
        state = "passed" if result["exit_code"] == 0 else "failed"
        # Limit the stored UTF-8 representation too (replacement characters can expand).
        log = result["log"].encode("utf-8")[:1048576].decode("utf-8", errors="ignore")
        store.finish_test_run(key, state, elapsed(), result["exit_code"], log)
        return {"run_id": key, "commit_sha": head, "state": state,
                "exit_code": result["exit_code"], "log": log}
    except (OSError, ValueError, RuntimeError, sqlite3.Error):
        store.finish_test_run(key, "interrupted", elapsed())
        raise
