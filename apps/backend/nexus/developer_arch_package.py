"""Restricted Arch package export from an independently reviewed native build."""
import gzip
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import time

from nexus.developer_access import managed_operation
from nexus.developer_build import MAX_ARTIFACT, compiler_boundary, fingerprint
from nexus.developer_import import _sync_directory
from nexus.developer_native_build import verify_native, compiler_failure, elf_arch
from nexus.developer_patch import NAME, SHA, digest
from nexus.developer_sandbox import _execute_command, workspace_lock
from nexus.developer_workspace import OID
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write
from nexus.local_update_state import inventory

ACTION = "developer.package.arch"


def package_identity(workspace, head):
    if (not isinstance(workspace, str) or not NAME.fullmatch(workspace)
            or not isinstance(head, str) or not OID.fullmatch(head)):
        raise ValueError("Invalid Arch package identity")
    suffix = digest(workspace.encode())[:16]
    name = "nexus-local-" + workspace.lower().replace("_", "-")[:32] + "-" + suffix
    version = "0.0.0.r" + head + "-1"
    return name, version, f"{name}-{version}-x86_64.pkg.tar.zst"


def package_tar(workspace, head, binary):
    name, version, _ = package_identity(workspace, head)
    if not isinstance(binary, bytes) or elf_arch(binary) != "x86_64":
        raise ValueError("Arch package profile requires x86_64 ELF")
    metadata = (f"pkgname = {name}\npkgbase = {name}\npkgver = {version}\n"
                "pkgdesc = NEXUS local native build\n"
                "xdata = pkgtype=pkg\nbuilddate = 0\npackager = NEXUS local\n"
                f"size = {len(binary)}\narch = x86_64\ndepend = glibc\n").encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        entry = tarfile.TarInfo(".PKGINFO")
        entry.mode = 0o644
        entry.size = len(metadata)
        archive.addfile(entry, io.BytesIO(metadata))
        for path in ("usr", "usr/bin"):
            entry = tarfile.TarInfo(path)
            entry.type = tarfile.DIRTYPE
            entry.mode = 0o755
            archive.addfile(entry)
        entry = tarfile.TarInfo("usr/bin/" + name)
        entry.mode = 0o755
        entry.size = len(binary)
        archive.addfile(entry, io.BytesIO(binary))
        mtree = ("#mtree\n"
                 f"./.PKGINFO type=file uid=0 gid=0 mode=644 time=0 size={len(metadata)} sha256digest={digest(metadata)}\n"
                 "./usr type=dir uid=0 gid=0 mode=755 time=0\n"
                 "./usr/bin type=dir uid=0 gid=0 mode=755 time=0\n"
                 f"./usr/bin/{name} type=file uid=0 gid=0 mode=755 time=0 size={len(binary)} sha256digest={digest(binary)}\n").encode()
        compressed = gzip.compress(mtree, mtime=0)
        entry = tarfile.TarInfo(".MTREE")
        entry.mode = 0o644
        entry.size = len(compressed)
        archive.addfile(entry, io.BytesIO(compressed))
    raw = buffer.getvalue()
    if len(raw) > MAX_ARTIFACT:
        raise ValueError("Arch archive exceeds capacity")
    return raw


def build_input(directory, expected_manifest):
    manifest = verify_native(directory, expected_manifest)
    if manifest["architecture"] != "x86_64":
        raise ValueError("Arch package profile requires x86_64")
    binary = _read(directory, "program", MAX_ARTIFACT)
    if manifest["artifacts"]["program"] != {"bytes": len(binary), "sha256": digest(binary)}:
        raise PermissionError("Native artifact changed")
    return manifest, binary


def verify_package(directory, expected_receipt):
    """Stored integrity against an independently held receipt digest."""
    directory = Path(directory)
    _canonical(directory, True)
    _canonical(directory / "receipt.json")
    raw = _read(directory, "receipt.json", 1024**2)
    if digest(raw) != expected_receipt:
        raise PermissionError("Arch receipt digest mismatch")
    doc = json.loads(raw)
    if (not isinstance(doc, dict) or doc.get("version") != 1
            or doc.get("kind") != "arch-local" or doc.get("installed") is not False
            or doc.get("signature") != "unsigned"
            or doc.get("architecture") != "x86_64"):
        raise ValueError("Invalid Arch package receipt")
    name, version, filename = package_identity(doc["workspace"], doc["commit_sha"])
    if (doc.get("filename") != filename or doc.get("name") != name or doc.get("pkgver") != version
            or {p.name for p in directory.iterdir()} != {filename, "receipt.json"}
            or doc.get("package") != fingerprint(directory, filename)):
        raise ValueError("Arch package integrity mismatch")
    return doc


def create_package(root, guardian, build_name, expected_manifest, target_name, *, confirm):
    if (not all(isinstance(n, str) and NAME.fullmatch(n) for n in (build_name, target_name))
            or not isinstance(expected_manifest, str) or not SHA.fullmatch(expected_manifest)):
        raise ValueError("Invalid Arch export identity")
    root = Path(root)
    builds, exports = root / "developer-builds", root / "developer-exports"
    original, target = builds / build_name, exports / target_name
    with managed_operation(root, guardian, approval_action=ACTION) as check, workspace_lock(builds):
        manifest, binary = build_input(original, expected_manifest)
        workspace, head = manifest["workspace"], manifest["commit_sha"]
        name, version, filename = package_identity(workspace, head)
        raw = package_tar(workspace, head, binary)
        tar_sha = digest(raw)
        scope = f"arch-package:{build_name}:{expected_manifest}:{head}:{target_name}:{tar_sha}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit Arch package confirmation required")
        check()
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        exports.mkdir(mode=0o700, exist_ok=True)
        _canonical(exports, True)
        _sync_directory(root)
        with workspace_lock(exports):
            if os.path.lexists(target):
                raise FileExistsError("Arch package destination already exists")
            manager, state = root.parents[3], root.parents[1]
            _canonical(manager, True)
            with tempfile.TemporaryDirectory(prefix=".developer-arch-", dir=manager) as temp:
                temp = Path(temp)
                source, packed, scratch = (temp / n for n in ("source", "packed", "scratch"))
                for directory in (source, packed, scratch):
                    directory.mkdir(mode=0o700)
                _write(source, "package.tar", raw)
                deadline = time.monotonic() + 60

                def execute(command, *, artifact):
                    result = _execute_command(command, temp, check, deadline, artifact=artifact)
                    if result["exit_code"]:
                        raise compiler_failure("Arch package operation failed", result)
                    check()
                    return result["log"]

                execute((*compiler_boundary(source, packed), "/usr/bin/zstd",
                         "-q", "-T1", "-3", "-o", "/out/" + filename,
                         "/workspace/package.tar"), artifact=True)
                if {p.name for p in packed.iterdir()} != {filename}:
                    raise ValueError("Unexpected compressed package output")
                package = fingerprint(packed, filename)
                execute((*compiler_boundary(packed, scratch), "/usr/bin/zstd",
                         "-q", "-d", "-o", "/out/decoded.tar", "/workspace/" + filename),
                        artifact=True)
                if ({p.name for p in scratch.iterdir()} != {"decoded.tar"}
                        or _read(scratch, "decoded.tar", MAX_ARTIFACT) != raw):
                    raise ValueError("Arch package decompression mismatch")
                (scratch / "decoded.tar").unlink()
                # Read only: no package DB from host, configuration or install hooks.
                query = execute((*compiler_boundary(packed, scratch, artifact=False),
                                 "/usr/bin/pacman", "--config", "/dev/null",
                                 "--dbpath", "/tmp", "--logfile", "/tmp/pacman.log",
                                 "-Qp", "/workspace/" + filename), artifact=False)
                if query.strip() != f"{name} {version}":
                    raise ValueError("Pacman package identity mismatch: " + repr(query[:1024]))
                if fingerprint(packed, filename) != package:
                    raise PermissionError("Compressed package changed")
                doc = {"version": 1, "kind": "arch-local", "name": name, "pkgver": version,
                       "filename": filename, "workspace": workspace, "commit_sha": head,
                       "architecture": "x86_64", "build": build_name,
                       "build_manifest_sha256": expected_manifest,
                       "program": manifest["artifacts"]["program"], "tar_sha256": tar_sha,
                       "package": package, "pacman_query": query.strip(),
                       "signature": "unsigned", "installed": False}
                encoded = (json.dumps(doc, sort_keys=True) + "\n").encode()
                receipt_sha = digest(encoded)
                _write(packed, "receipt.json", encoded)
                verify_package(packed, receipt_sha)
                fd = os.open(packed / filename, os.O_RDONLY | os.O_NOFOLLOW)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
                _sync_directory(packed)
                if build_input(original, expected_manifest) != (manifest, binary):
                    raise PermissionError("Native build changed during packaging")
                inventory(state, prepared=(packed, target.relative_to(state).as_posix()))
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    if os.path.lexists(target):
                        raise FileExistsError("Arch package destination already exists")
                    os.rename(packed, target)
                    _sync_directory(exports)
                check()
                return {**doc, "export": target_name, "receipt_sha256": receipt_sha}
