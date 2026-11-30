"""Generate a restricted local Arch package without running the package manager."""
import gzip
import hashlib
import io
import json
import os
import re
import stat
import tarfile
import tempfile
from pathlib import Path

from nexus.developer_install import private_directory, read_json, receipt_for, source_build, validate_identity

MAX_BINARY = 16 * 1024 * 1024
MAX_TAR = MAX_BINARY + 65536


def package_identity(workspace, head):
    validate_identity(workspace, head)
    suffix = hashlib.sha256(workspace.encode()).hexdigest()[:16]
    name = "nexus-local-" + workspace.lower().replace("_", "-")[:32] + "-" + suffix
    version = "0.0.0.r" + head + "-1"
    return name, version, f"{name}-{version}-x86_64.pkg.tar.gz"


def binary_bytes(path, artifact):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= MAX_BINARY:
            raise ValueError("Invalid native binary")
        raw = handle.read(MAX_BINARY + 1)
    if len(raw) != info.st_size or artifact != {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}:
        raise ValueError("Native binary changed")
    return raw


def package_tar(workspace, head, binary):
    name, version, _ = package_identity(workspace, head)
    if not isinstance(binary, bytes) or not 0 < len(binary) <= MAX_BINARY:
        raise ValueError("Invalid binary size")
    metadata = (f"pkgname = {name}\npkgbase = {name}\npkgver = {version}\n"
                "pkgdesc = NEXUS local native build\nbuilddate = 0\n"
                f"packager = NEXUS local\nsize = {len(binary)}\narch = x86_64\ndepend = glibc\n").encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for path in ("usr", "usr/bin"):
            entry = tarfile.TarInfo(path)
            entry.type = tarfile.DIRTYPE
            entry.mode = 0o755
            archive.addfile(entry)
        for path, content, mode in ((".PKGINFO", metadata, 0o644), ("usr/bin/" + name, binary, 0o755)):
            entry = tarfile.TarInfo(path)
            entry.mode = mode
            entry.size = len(content)
            archive.addfile(entry, io.BytesIO(content))
    return buffer.getvalue()


def expected_package(data, workspace, head):
    source, manifest = source_build(data, workspace, head)
    if manifest["architecture"] != "x86_64":
        raise ValueError("Arch package profile requires x86_64")
    receipt = receipt_for(workspace, head, manifest)
    binary = binary_bytes(source / "program", receipt["artifact"])
    _, _, filename = package_identity(workspace, head)
    return receipt, filename, package_tar(workspace, head, binary)


def package_target(data, workspace, head):
    validate_identity(workspace, head)
    private_directory(data)
    exports = data / "developer-exports"
    private_directory(exports)
    return exports / (workspace + "-arch-" + head)


def verify_package(directory, receipt, filename, expected_tar):
    private_directory(directory)
    if {p.name for p in directory.iterdir()} != {filename, "receipt.json"}:
        raise ValueError("Unexpected package files")
    fd = os.open(directory / filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= MAX_TAR:
            raise ValueError("Invalid package file")
        packed = handle.read(MAX_TAR + 1)
    if len(packed) != info.st_size:
        raise ValueError("Package changed while reading")
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
        if stream.read(MAX_TAR + 1) != expected_tar or stream.read(1):
            raise ValueError("Package content mismatch")
    evidence = {"version": 1, "kind": "arch-local", "build": receipt, "filename": filename,
                "package_sha256": hashlib.sha256(packed).hexdigest(), "bytes": len(packed)}
    if read_json(directory / "receipt.json") != evidence:
        raise ValueError("Package receipt mismatch")
    return evidence


def create_package(data, workspace, head, approved_receipt, check):
    check()
    target = package_target(data, workspace, head)
    if os.path.lexists(target):
        raise ValueError("Package already exists")
    receipt, filename, raw = expected_package(data, workspace, head)
    if receipt != approved_receipt:
        raise ValueError("Build changed after approval")
    check()
    with tempfile.TemporaryDirectory(prefix=".arch-", dir=target.parent) as staging:
        directory = Path(staging)
        packed = gzip.compress(raw, mtime=0)
        (directory / filename).write_bytes(packed)
        evidence = {"version": 1, "kind": "arch-local", "build": receipt, "filename": filename,
                    "package_sha256": hashlib.sha256(packed).hexdigest(), "bytes": len(packed)}
        (directory / "receipt.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        verify_package(directory, receipt, filename, raw)
        check()
        if os.path.lexists(target):
            raise ValueError("Package already exists")
        directory.rename(target)
    return {"path": str(target / filename), **evidence}
