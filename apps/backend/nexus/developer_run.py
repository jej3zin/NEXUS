"""One-shot supervised execution of an independently reviewed installation."""
import os
from pathlib import Path
import tempfile
import time

from nexus.developer_access import managed_operation
from nexus.developer_build import MAX_ARTIFACT
from nexus.developer_install import verify_installed
from nexus.developer_patch import NAME, SHA, digest
from nexus.developer_sandbox import _execute_command, file_size_limit, workspace_lock
from nexus.developer_workspace import OID
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write

ACTION = "developer.run.native"
TIMEOUT = 30


def installed_input(directory, expected_receipt, target_name):
    doc = verify_installed(directory, expected_receipt)
    if (doc.get("name") != target_name
            or not isinstance(doc.get("commit_sha"), str)
            or not OID.fullmatch(doc["commit_sha"])):
        raise ValueError("Invalid installed application identity")
    binary = _read(directory, "program", MAX_ARTIFACT)
    if doc["program"] != {"bytes": len(binary), "sha256": digest(binary)}:
        raise PermissionError("Installed program changed")
    return doc, binary


def launch_command(stage):
    """Internal fixed argv; no user arguments, shell, host home, or writable bind."""
    _canonical(stage, True)
    if {entry.name for entry in stage.iterdir()} != {"program"}:
        raise ValueError("Unexpected executable staging contents")
    meta = _canonical(stage / "program")
    if meta.st_mode & 0o7777 != 0o700:
        raise ValueError("Invalid temporary executable mode")
    return ("/usr/bin/bwrap", "--unshare-all", "--die-with-parent",
            "--new-session", "--cap-drop", "ALL", "--clearenv",
            "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp",
            "--setenv", "LC_ALL", "C", "--ro-bind", "/usr", "/usr",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--ro-bind", str(stage), "/workspace",
            "--chdir", "/workspace", "/usr/bin/prlimit", "--as=1073741824",
            "--cpu=30", f"--fsize={file_size_limit()}", "--nofile=128",
            "--core=0", "--nproc=64", "--", "/workspace/program")


def run_native(root, guardian, target_name, expected_receipt, *, confirm):
    """Execute exact bytes once; no persistent activation or host installation.

    A trusted human controller supplies confirm; a model/HTTP caller must
    never be allowed to provide this callback or arbitrary command arguments.
    """
    if (not isinstance(target_name, str) or not NAME.fullmatch(target_name)
            or not isinstance(expected_receipt, str) or not SHA.fullmatch(expected_receipt)):
        raise ValueError("Invalid application run identity")
    root = Path(root)
    installed = root / "developer-installed"
    target = installed / target_name
    with managed_operation(root, guardian, approval_action=ACTION) as check, workspace_lock(installed):
        doc, binary = installed_input(target, expected_receipt, target_name)
        binary_sha = digest(binary)
        scope = f"run-native:{target_name}:{expected_receipt}:{doc['commit_sha']}:{binary_sha}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit application run confirmation required")
        check()
        if installed_input(target, expected_receipt, target_name) != (doc, binary):
            raise PermissionError("Installed application changed")
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        manager = root.parents[3]
        _canonical(manager, True)
        with tempfile.TemporaryDirectory(prefix=".developer-run-", dir=manager) as temp:
            temporary = Path(temp)
            stage = temporary / "executable"
            stage.mkdir(mode=0o700)
            _write(stage, "program", binary)
            if _read(stage, "program", MAX_ARTIFACT) != binary:
                raise PermissionError("Temporary executable differs from approved bytes")
            (stage / "program").chmod(0o700)
            command = launch_command(stage)
            check()
            result = _execute_command(command, temporary, check,
                                      time.monotonic() + TIMEOUT, artifact=False)
            check()
            if installed_input(target, expected_receipt, target_name) != (doc, binary):
                raise PermissionError("Installed application changed during execution")
            return {"name": target_name, "commit_sha": doc["commit_sha"],
                    "receipt_sha256": expected_receipt, "program_sha256": binary_sha,
                    "state": "completed" if result["exit_code"] == 0 else "failed",
                    "exit_code": result["exit_code"], "log": result["log"],
                    "log_sha256": digest(result["log"].encode("utf-8")),
                    "activation": "not-authorized", "network": "disabled"}
