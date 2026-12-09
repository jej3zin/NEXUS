"""Export a relocation-tested release from a completed isolated build.

Trusted host controller only. Candidate code is never imported on the host.
Local digests bind exported bytes to this execution, not signed provenance.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import uuid

MAX_ENTRIES = 100_000
MAX_BYTES = 8 * 1024**3
FORMAT = "nexus-local-release-v1"
PYTHON = "runtime/python/bin/python3.12"
DESKTOP = "apps/desktop/src-tauri/target/release/nexus-desktop"


def _ordinary_dir(path):
    path = Path(path)
    if path.resolve(strict=True) != path or not stat.S_ISDIR(path.lstat().st_mode):
        raise ValueError("Expected canonical ordinary directory")
    return path


def _private(path):
    path = _ordinary_dir(path)
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Unsafe export directory")
    return path


def _sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _copy_tree(source, destination, *, allow_links=False, exclude=(), exclude_paths=()):
    """Copy bounded ordinary data; resolve only internal links when allowed."""
    source = _ordinary_dir(source)
    count = total = 0
    omitted = tuple(source / relative for relative in exclude_paths)

    def visit(path, target, ancestors):
        nonlocal count, total
        if any(path.is_relative_to(item) for item in omitted):
            return
        count += 1
        if count > MAX_ENTRIES:
            raise ValueError("Export entry limit exceeded")
        meta = path.lstat()
        if meta.st_uid != os.getuid() or meta.st_mode & 0o7000:
            raise PermissionError("Unsafe export input")
        if stat.S_ISLNK(meta.st_mode):
            if not allow_links or os.path.isabs(os.readlink(path)):
                raise ValueError("Unexpected export link")
            path = path.resolve(strict=True)
            if not path.is_relative_to(source):
                raise ValueError("Escaping export link")
            if any(path.is_relative_to(item) for item in omitted):
                raise ValueError("Link to excluded Python dependency tree")
            meta = path.lstat()
        if meta.st_uid != os.getuid() or meta.st_mode & 0o7000:
            raise PermissionError("Unsafe resolved export input")
        if stat.S_ISDIR(meta.st_mode):
            identity = (meta.st_dev, meta.st_ino)
            if identity in ancestors:
                raise ValueError("Export link cycle")
            target.mkdir(mode=0o700)
            for child in sorted(path.iterdir()):
                if child.name in exclude or child.name.endswith((".pyc", ".pyo")):
                    continue
                visit(child, target / child.name, ancestors | {identity})
            _sync(target)
        elif stat.S_ISREG(meta.st_mode):
            if meta.st_size > MAX_BYTES - total:
                raise ValueError("Export byte limit exceeded")
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as src, target.open("xb") as dst:
                before = os.fstat(src.fileno())
                if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                        or before.st_mode & 0o7000 or (before.st_dev, before.st_ino) != (meta.st_dev, meta.st_ino)):
                    raise ValueError("Replaced export input")
                size = 0
                while chunk := src.read(1024 * 1024):
                    size += len(chunk)
                    if size > meta.st_size or size > MAX_BYTES - total:
                        raise ValueError("Export input grew")
                    dst.write(chunk)
                after = os.fstat(src.fileno())
                if size != meta.st_size or (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns):
                    raise ValueError("Export input changed")
                total += size
                os.fchmod(dst.fileno(), 0o700 if meta.st_mode & 0o111 else 0o600)
                dst.flush()
                os.fsync(dst.fileno())
        else:
            raise ValueError("Special export input")

    visit(source, destination, set())


def _python_source(source, seed_home):
    cfg = _ordinary_dir(source / "apps/backend/.venv") / "pyvenv.cfg"
    if not stat.S_ISREG(cfg.lstat().st_mode) or cfg.stat().st_size > 4096:
        raise ValueError("Invalid virtual environment config")
    homes = [line.partition("=")[2].strip() for line in cfg.read_text().splitlines()
             if line.partition("=")[0].strip() == "home"]
    if len(homes) != 1:
        raise ValueError("Missing managed Python home")
    match = re.fullmatch(r"/home/\.local/share/uv/python/(cpython-3\.12(?:\.[0-9]+)?-linux-[a-z0-9_-]+)/bin", homes[0])
    if not match:
        raise ValueError("Expected seed-backed Python 3.12 installation")
    installations = _ordinary_dir(seed_home / ".local/share/uv/python")
    python = (installations / match.group(1)).resolve(strict=True)
    if (python.parent != installations
            or not re.fullmatch(r"cpython-3\.12\.[0-9]+-linux-[a-z0-9_-]+", python.name)):
        raise ValueError("Managed Python alias escapes or mismatches seed")
    return _ordinary_dir(python)


def _copy_executable(source, target, *, script=False):
    # Reuse bounded regular-tree copy for the one binary without copying
    # the entire Rust target directory.
    if source.resolve(strict=True) != source:
        raise ValueError("Unexpected desktop executable link")
    meta = source.lstat()
    if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
            or meta.st_mode & 0o7000 or (not script and not meta.st_mode & 0o100)
            or not 0 < meta.st_size <= (1024**2 if script else 1024**3)):
        raise ValueError("Invalid desktop executable")
    target.parent.mkdir(mode=0o700, parents=True)
    with source.open("rb") as src, target.open("xb") as dst:
        before = os.fstat(src.fileno())
        if (before.st_dev, before.st_ino) != (meta.st_dev, meta.st_ino):
            raise ValueError("Replaced desktop executable")
        size = 0
        while chunk := src.read(1024 * 1024):
            size += len(chunk)
            if size > meta.st_size:
                raise ValueError("Desktop executable grew")
            dst.write(chunk)
        after = os.fstat(src.fileno())
        if size != meta.st_size or (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError("Desktop executable changed")
        os.fchmod(dst.fileno(), 0o700)
        dst.flush()
        os.fsync(dst.fileno())
    _sync(target.parent)


def assemble(source, seed_home, destination):
    source = _ordinary_dir(source)
    seed_home = _ordinary_dir(seed_home)
    destination = Path(destination)
    destination.mkdir(mode=0o700)
    python = destination / "runtime/python"
    python.parent.mkdir(mode=0o700)
    # Never read or merge the interpreter distribution's preinstalled
    # site-packages. Only the environment populated by locked uv sync is used.
    _copy_tree(_python_source(source, seed_home), python, allow_links=True,
               exclude=("__pycache__",),
               exclude_paths=("lib/python3.12/site-packages",))
    packages = python / "lib/python3.12/site-packages"
    if os.path.lexists(packages):
        raise ValueError("Unexpected dependency directory after interpreter copy")
    _copy_tree(source / "apps/backend/.venv/lib/python3.12/site-packages",
               packages, exclude=("__pycache__",))
    backend = destination / "apps/backend"
    backend.mkdir(mode=0o700, parents=True)
    _copy_tree(source / "apps/backend/nexus", backend / "nexus",
               exclude=("__pycache__", ".pytest_cache"))
    _copy_executable(source / DESKTOP, destination / DESKTOP)
    # Only the two fixed G6 entry points; no arbitrary source scripts or tools.
    for relative in ("scripts/start-profile.py", "scripts/consolidation/endurance_pilot.py"):
        _copy_executable(source / relative, destination / relative, script=True)
    if not (destination / PYTHON).is_file() or not os.access(destination / PYTHON, os.X_OK):
        raise ValueError("Missing packaged Python")
    marker = destination / "release-format"
    with marker.open("x") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(FORMAT + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    for directory, _, _ in os.walk(destination, topdown=False):
        _sync(Path(directory))


def export(source, seed_home, reports, *, head, probe, digest):
    """Only publish after a read-only relocated package health test."""
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise ValueError("Invalid release commit")
    reports = _private(reports)
    artifacts = reports / "artifacts"
    artifacts.mkdir(mode=0o700, exist_ok=True)
    _private(artifacts)
    with tempfile.TemporaryDirectory(prefix=".export-", dir=artifacts) as temp:
        package = Path(temp) / "release"
        assemble(source, seed_home, package)
        expected = digest(package)
        probe(package, head)
        if digest(package) != expected:
            raise PermissionError("Package changed during health probe")
        name = head + "-" + uuid.uuid4().hex
        target = artifacts / name
        if os.path.lexists(target):
            raise FileExistsError("Artifact already exists")
        os.rename(package, target)
        _sync(artifacts)
    return {"format": FORMAT, "name": name, "sha256": expected,
            "packaged_health": True}
