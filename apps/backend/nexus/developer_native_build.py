"""Fixed native Linux C compilation; no execution or installation of output."""
import io
import json
import os
from pathlib import Path
import platform
import re
import stat
import struct
import tarfile
import tempfile
import time

from nexus.developer_access import managed_operation
from nexus.developer_build import (MAX_ARTIFACT, compiler_boundary, exact_commit_files,
                                   fingerprint, source_archive)
from nexus.developer_import import _sync_directory
from nexus.developer_patch import NAME, SHA, digest, snapshot
from nexus.developer_sandbox import _execute_command, workspace_lock
from nexus.developer_workspace import OID, loose_objects
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write
from nexus.local_update_state import inventory

ACTION = "developer.build.native"
MAX_C_FILES = 32
MAX_C_BYTES = 1024**2
CC = ("/usr/bin/cc", "-std=c17", "-O2", "-Wall", "-Wextra", "-I", "/workspace",
      "-o", "/out/program")


def compiler_executable():
    """Resolve the trusted host compiler before entering the /usr-only sandbox.

    A distribution may route cc through an alternatives symlink under /etc.
    Do not mount /etc, inherit PATH, or accept an arbitrary compiler command.
    Reject compiler caches/wrappers whose canonical name is not a supported driver.
    """
    try:
        executable = Path("/usr/bin/cc").resolve(strict=True)
        info = executable.stat()
    except OSError as exc:
        raise ValueError("Native compiler unavailable at /usr/bin/cc") from exc
    return validate_compiler_target(executable, info)


def validate_compiler_target(executable, info):
    """Validate canonical driver metadata; never infer ownership from overflow UIDs."""
    if (executable.parent != Path("/usr/bin")
            or not re.fullmatch(r"(?:[A-Za-z0-9_.+-]+-)?(?:gcc|clang|cc)(?:-[0-9][0-9.]*)?", executable.name)
            or not stat.S_ISREG(info.st_mode) or info.st_uid != 0
            or info.st_mode & 0o022 or not info.st_mode & 0o111):
        raise ValueError(f"Unsupported native compiler target: {str(executable)!r} "
                         f"(uid={info.st_uid}, mode={info.st_mode:#o})")
    return str(executable)


def compiler_failure(label, result):
    # Keep diagnostics bounded and escape terminal control characters.
    return ValueError(f"{label} (exit={result['exit_code']}, output={result['log'][:1024]!r})")


def compiler_argv(files):
    sources = sorted(path for path in files if path.endswith(".c"))
    inputs = sorted(path for path in files if path.endswith((".c", ".h")))
    if ("main.c" not in sources or len(sources) > MAX_C_FILES
            or len(inputs) > 64 or sum(len(files[path]) for path in inputs) > MAX_C_BYTES
            or any(not files[path] or b"\0" in files[path] for path in inputs)):
        raise ValueError("Unsupported C source set")
    for path in inputs:
        files[path].decode("utf-8")
    return (*CC, *("/workspace/" + path for path in sources)), inputs


def elf_arch(raw):
    if len(raw) < 64 or raw[:7] != b"\x7fELF\x02\x01\x01":
        raise ValueError("Expected 64-bit little-endian ELF")
    kind, machine, version = struct.unpack_from("<HHI", raw, 16)
    arch = {62: "x86_64", 183: "aarch64"}.get(machine)
    if kind not in {2, 3} or version != 1 or arch != platform.machine():
        raise ValueError("Unsupported native executable")
    return arch


def portable_tar(program):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        entry = tarfile.TarInfo("bin/program")
        entry.mode = 0o755
        entry.size = len(program)
        tar.addfile(entry, io.BytesIO(program))
    raw = stream.getvalue()
    if len(raw) > MAX_ARTIFACT:
        raise ValueError("Portable package exceeds capacity")
    return raw


ARTIFACTS = ("source.tar", "program", "package.tar", "build.log")


def verify_native(directory, expected_manifest):
    """Verify bytes against independently reviewed manifest; never execute output."""
    directory = Path(directory)
    _canonical(directory, True)
    _canonical(directory / "manifest.json")
    raw = _read(directory, "manifest.json", 1024**2)
    if digest(raw) != expected_manifest:
        raise PermissionError("Native manifest digest mismatch")
    doc = json.loads(raw)
    if (not isinstance(doc, dict) or doc.get("version") != 1
            or doc.get("kind") != "linux-c-portable" or doc.get("installed") is not False
            or {p.name for p in directory.iterdir()} != {"manifest.json", *ARTIFACTS}
            or doc.get("artifacts") != {name: fingerprint(directory, name) for name in ARTIFACTS}):
        raise ValueError("Native artifact manifest mismatch")
    program = _read(directory, "program", MAX_ARTIFACT)
    if ((directory / "program").stat().st_mode & 0o111
            or doc.get("architecture") != elf_arch(program)
            or _read(directory, "package.tar", MAX_ARTIFACT) != portable_tar(program)):
        raise ValueError("Native package or executable metadata mismatch")
    return doc


def build_native(root, guardian, workspace_name, head, source_name, receipt_sha,
                 build_name, *, confirm):
    if (not all(isinstance(n, str) and NAME.fullmatch(n)
                for n in (workspace_name, source_name, build_name))
            or not isinstance(head, str) or not OID.fullmatch(head)
            or not isinstance(receipt_sha, str) or not SHA.fullmatch(receipt_sha)):
        raise ValueError("Invalid native build identity")
    root = Path(root)
    imports, workspaces = root / "source-imports", root / "workspaces"
    draft, work = imports / source_name, workspaces / workspace_name
    builds = root / "developer-builds"
    target = builds / build_name
    with managed_operation(root, guardian, approval_action=ACTION) as check, workspace_lock(imports), workspace_lock(workspaces):
        files, dirs = snapshot(draft, receipt_sha, check)
        objects = loose_objects(work, head, check)
        tree = exact_commit_files(objects, head, files, check)
        argv, inputs = compiler_argv(files)
        executable = compiler_executable()
        argv = (executable, *argv[1:])
        dir_sha = digest(json.dumps(dirs, separators=(",", ":")).encode())
        scope = f"native-build:{workspace_name}:{head}:{tree}:{source_name}:{receipt_sha}:{dir_sha}:{build_name}:{executable}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit native build confirmation required")
        check()
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        builds.mkdir(mode=0o700, exist_ok=True)
        _canonical(builds, True)
        _sync_directory(root)
        with workspace_lock(builds):
            if os.path.lexists(target):
                raise FileExistsError("Build destination already exists")
            manager, state = root.parents[3], root.parents[1]
            _canonical(manager, True)
            with tempfile.TemporaryDirectory(prefix=".developer-native-", dir=manager) as temp:
                source, output = Path(temp) / "source", Path(temp) / "output"
                source.mkdir(mode=0o700)
                output.mkdir(mode=0o700)
                for path in inputs:
                    check()
                    _write(source, path, files[path])
                boundary = compiler_boundary(source, output, artifact=True)
                probe_boundary = compiler_boundary(source, output, artifact=False)
                deadline = time.monotonic() + 60
                version = _execute_command((*probe_boundary, executable, "--version"),
                                           Path(temp), check, deadline)
                if version["exit_code"] or not version["log"].strip() or len(version["log"].encode()) > 4096:
                    raise compiler_failure("Native compiler identity unavailable", version)
                if any(output.iterdir()):
                    raise ValueError("Unexpected compiler version output")
                result = _execute_command((*boundary, *argv), Path(temp), check, deadline, artifact=True)
                if result["exit_code"] != 0:
                    raise compiler_failure("Native compilation failed", result)
                if {p.name for p in output.iterdir()} != {"program"}:
                    raise ValueError("Unexpected native compiler output")
                program_path = output / "program"
                _canonical(program_path)
                program = _read(output, "program", MAX_ARTIFACT)
                arch = elf_arch(program)
                # Store inert bytes. The package describes executable mode,
                # but extraction/installation needs a separate approved action.
                program_path.chmod(0o600)
                fd = os.open(program_path, os.O_RDONLY | os.O_NOFOLLOW)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
                _write(output, "source.tar", source_archive(files, dirs))
                _write(output, "package.tar", portable_tar(program))
                log = result["log"].encode("utf-8")
                if len(log) > 1024**2:
                    raise ValueError("Compiler log exceeds capacity")
                _write(output, "build.log", log or b"Compiler exited successfully with no output.\n")
                manifest = {"version": 1, "kind": "linux-c-portable", "workspace": workspace_name,
                            "commit_sha": head, "tree_sha": tree, "source": source_name,
                            "source_receipt_sha256": receipt_sha, "directory_sha256": dir_sha,
                            "architecture": arch, "compiler": version["log"].strip(),
                            "argv": list(argv), "inputs": {path: digest(files[path]) for path in inputs},
                            "network": "disabled", "installed": False,
                            "artifacts": {name: fingerprint(output, name) for name in ARTIFACTS}}
                encoded = (json.dumps(manifest, sort_keys=True) + "\n").encode()
                _write(output, "manifest.json", encoded)
                manifest_sha = digest(encoded)
                verify_native(output, manifest_sha)
                if (compiler_executable() != executable or snapshot(draft, receipt_sha, check) != (files, dirs)
                        or loose_objects(work, head, check) != objects):
                    raise PermissionError("Native build inputs changed")
                inventory(state, prepared=(output, target.relative_to(state).as_posix()))
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    if os.path.lexists(target):
                        raise FileExistsError("Build destination already exists")
                    os.rename(output, target)
                    _sync_directory(builds)
                check()
                return {"build": build_name, "manifest_sha256": manifest_sha, **manifest}
