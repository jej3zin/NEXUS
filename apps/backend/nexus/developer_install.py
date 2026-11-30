"""Private per-user installation of verified portable native builds (Linux)."""
import json
import os
import re
import stat
import tempfile
import hashlib
from pathlib import Path

from nexus.developer_build import fingerprint
from nexus.developer_native_build import verify_native


def private_directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Unsafe private directory")


def read_json(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Invalid metadata file")
        raw = handle.read(32769)
    if len(raw) > 32768:
        raise ValueError("Metadata too large")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Invalid metadata")
    return value


def validate_identity(workspace, head):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", workspace) or not re.fullmatch(r"[0-9a-f]{40}", head):
        raise ValueError("Invalid installation identity")


def install_target(data, workspace, head, *, create=False):
    validate_identity(workspace, head)
    private_directory(data)
    root = data / "developer-installed"
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    private_directory(root)
    return root / (workspace + "-" + head)


def source_build(data, workspace, head):
    validate_identity(workspace, head)
    exports = data / "developer-exports"
    private_directory(data)
    private_directory(exports)
    source = exports / (workspace + "-native-" + head)
    private_directory(source)
    manifest = read_json(source / "manifest.json")
    if manifest.get("workspace") != workspace or manifest.get("commit_sha") != head:
        raise ValueError("Build identity mismatch")
    verify_native(source, manifest)
    return source, manifest


def receipt_for(workspace, head, manifest):
    return {"version": 1, "workspace": workspace, "commit_sha": head,
            "architecture": manifest["architecture"], "artifact": manifest["artifacts"]["program"],
            "build_manifest_sha256": hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}


def verify_installed(target, workspace, head):
    private_directory(target)
    if {p.name for p in target.iterdir()} != {"program", "receipt.json"}:
        raise ValueError("Unexpected installed files; inspect manually")
    receipt = read_json(target / "receipt.json")
    if (receipt.get("version") != 1 or receipt.get("workspace") != workspace or receipt.get("commit_sha") != head
            or receipt.get("artifact") != fingerprint(target / "program")):
        raise ValueError("Installed artifact mismatch")
    info = (target / "program").lstat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("Unexpected executable ownership or mode")
    return receipt


def install_native(data, workspace, head, approved_receipt, check):
    check()
    target = install_target(data, workspace, head, create=True)
    if os.path.lexists(target):
        raise ValueError("Installation already exists")
    source, manifest = source_build(data, workspace, head)
    receipt = receipt_for(workspace, head, manifest)
    if receipt != approved_receipt:
        raise ValueError("Build changed after confirmation")
    with tempfile.TemporaryDirectory(prefix=".install-", dir=target.parent) as staging:
        out = Path(staging)
        fd = os.open(source / "program", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle, (out / "program").open("xb") as executable:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != receipt["artifact"]["bytes"]:
                raise ValueError("Build changed while copying")
            remaining = info.st_size
            while remaining:
                check()
                chunk = handle.read(min(65536, remaining))
                if not chunk:
                    raise ValueError("Incomplete executable")
                executable.write(chunk)
                remaining -= len(chunk)
            if handle.read(1):
                raise ValueError("Executable grew while copying")
        (out / "program").chmod(0o700)
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        verify_installed(out, workspace, head)
        check()
        if os.path.lexists(target):
            raise ValueError("Installation already exists")
        out.rename(target)
    return {"path": str(target / "program"), **receipt}


def uninstall_native(data, workspace, head, approved_receipt, check):
    target = install_target(data, workspace, head)
    if verify_installed(target, workspace, head) != approved_receipt:
        raise ValueError("Installation changed after confirmation")
    check()
    # Remove only the two known verified files. Do not recursively delete a workspace.
    staging = Path(tempfile.mkdtemp(prefix=".remove-", dir=target.parent))
    retired = staging / "retired"
    # On interruption preserve the quarantine; never recursively delete it.
    target.rename(retired)
    if verify_installed(retired, workspace, head) != approved_receipt:
        raise ValueError("Retired installation changed; inspect quarantine")
    check()
    (retired / "program").unlink()
    (retired / "receipt.json").unlink()
    retired.rmdir()
    staging.rmdir()
    return {"workspace": workspace, "commit_sha": head, "state": "removed"}
