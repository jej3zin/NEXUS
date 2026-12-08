"""Bounded local source import, without trusting repository metadata."""
import hashlib
import io
import os
import stat
import tarfile
from pathlib import PurePosixPath
from nexus.guardian_storage import _canonical

MAX_ARCHIVE = 16 * 1024 * 1024
MAX_FILE = 1024 * 1024
MAX_ENTRIES = 512
MAX_TOTAL = 8 * 1024 * 1024


def read_source_archive(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_ARCHIVE:
            raise ValueError("Invalid source archive")
        data = handle.read(MAX_ARCHIVE + 1)
        after = os.fstat(handle.fileno())
        if (len(data) != info.st_size or
                (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns) !=
                (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise ValueError("Source archive changed or exceeded limit")
    return data, hashlib.sha256(data).hexdigest()


def private_parents(root, parts, check):
    """Create each implicit directory privately, independent of process umask.

    Path.mkdir(parents=True, mode=0o700) applies the requested mode only
    to the final component. Never repair or accept unsafe existing paths.
    """
    parent = root
    for part in parts:
        check()
        parent = parent / part
        parent.mkdir(mode=0o700, exist_ok=True)
        _canonical(parent, True)
    return parent


def unpack_source(data, destination, check):
    """Only write into a new, private, empty staging directory."""
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_ARCHIVE:
        raise ValueError("Invalid archive size")
    info = _canonical(destination, True)
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or any(destination.iterdir())):
        raise ValueError("Unsafe import staging directory")
    seen = set()
    paths = set()
    total = files = 0
    manifest = []
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for entry in archive:
            check()
            name = PurePosixPath(entry.name)
            if (entry.name != name.as_posix() and entry.name != name.as_posix() + "/" or name.is_absolute() or not name.parts or len(name.parts) > 16
                    or len(entry.name.encode("utf-8")) > 1024
                    or any(part == ".." or part.casefold() == ".git"
                           or any(ord(ch) < 32 or ord(ch) == 127 for ch in part)
                           for part in name.parts)):
                raise ValueError("Unsafe source path")
            paths.update((name, *name.parents))
            if name in seen or len(seen) >= MAX_ENTRIES or len(paths) > MAX_ENTRIES + 1:
                raise ValueError("Duplicate or excessive archive entries")
            seen.add(name)
            target = destination.joinpath(*name.parts)
            if entry.isdir():
                private_parents(destination, name.parts, check)
                continue
            if not entry.isfile() or entry.issparse() or not 0 <= entry.size <= MAX_FILE:
                raise ValueError("Unsupported source entry")
            total += entry.size
            if total > MAX_TOTAL:
                raise ValueError("Import size limit exceeded")
            private_parents(destination, name.parts[:-1], check)
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as output, archive.extractfile(entry) as content:
                digest = hashlib.sha256()
                remaining = entry.size
                while remaining:
                    check()
                    chunk = content.read(min(65536, remaining))
                    if not chunk:
                        raise ValueError("Incomplete source entry")
                    output.write(chunk)
                    digest.update(chunk)
                    remaining -= len(chunk)
                output.flush()
                os.fsync(output.fileno())
            manifest.append({"path": name.as_posix(), "bytes": entry.size, "sha256": digest.hexdigest()})
            files += 1
    check()
    if not files:
        raise ValueError("Source archive contains no files")
    return {"files": files, "bytes": total, "manifest": sorted(manifest, key=lambda item: item["path"])}


IMPORT_ACTION = "developer.source.import"


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def stage_import(root, guardian, name, archive, expected_sha256, *, confirm):
    """Trusted controller only. Prepare a source draft, never a Git checkout."""
    import json
    from pathlib import Path
    import re
    import tempfile
    from nexus.developer_access import managed_operation
    from nexus.developer_sandbox import workspace_lock
    from nexus.local_update_state import inventory

    if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name)
            or not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256)):
        raise ValueError("Invalid import identity")
    root = Path(root)
    with managed_operation(root, guardian, approval_action=IMPORT_ACTION) as check:
        data, digest = read_source_archive(archive)
        if digest != expected_sha256:
            raise PermissionError("Source archive digest mismatch")
        scope = f"source-import:{name}:{digest}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit import confirmation required")
        check()
        token = guardian.approve(IMPORT_ACTION, scope)
        guardian.require(IMPORT_ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        imports = root / "source-imports"
        imports.mkdir(mode=0o700, exist_ok=True)
        _canonical(imports, True)
        _sync_directory(root)
        target = imports / name
        with workspace_lock(imports):
            if os.path.lexists(target):
                raise FileExistsError("Source draft already exists")
            # Stage outside the release state so preflight sees exactly the
            # proposed permanent tree, not temporary names. Same-filesystem
            # rename is required; EXDEV fails closed.
            state = root.parents[1]
            staging_parent = root.parents[3]
            _canonical(staging_parent, True)
            with tempfile.TemporaryDirectory(prefix=".developer-import-", dir=staging_parent) as temporary:
                wrapper = Path(temporary) / "draft"
                wrapper.mkdir(mode=0o700)
                source = wrapper / "source"
                source.mkdir(mode=0o700)
                result = unpack_source(data, source, check)
                receipt = dict(result, version=1, archive_sha256=digest, name=name,
                               state="prepared", executable=False)
                fd = os.open(wrapper / "receipt.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(receipt, stream, sort_keys=True)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                for directory, _, _ in os.walk(wrapper, topdown=False):
                    check()
                    _sync_directory(Path(directory))
                check()
                inventory(state, prepared=(wrapper, target.relative_to(state).as_posix()))
                check()
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    if os.path.lexists(target):
                        raise FileExistsError("Source draft already exists")
                    # Cooperating writers are serialized. A prepared draft is
                    # non-executable evidence, not an approval for later actions.
                    os.rename(wrapper, target)
                    _sync_directory(imports)
                check()
                return receipt
