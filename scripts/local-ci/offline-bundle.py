#!/usr/bin/env python3
"""Explicit, local-only dependency seed. Never execute candidate code or download."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import stat
import tempfile

MAX_BYTES = 32 * 1024**3
MAX_ENTRIES = 500_000
LAYOUT = {
    "driver": ".local/bin/tauri-driver",
    "uv_binary": ".local/bin/uv",

    "uv_cache": ".cache/uv",
    "npm_cache": ".npm/_cacache",
    "cargo_registry": ".cargo/registry",
    "uv_python": ".local/share/uv/python",
}
EXECUTABLES = {"driver", "uv_binary"}


def private_directory(path):
    meta = path.lstat()
    if (not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid()
            or meta.st_mode & 0o077):
        raise PermissionError("Expected private directory: " + str(path))


def uv_cache_filter(root):
    """Exclude only regenerable UV environment artifacts from a local snapshot."""
    root = root.resolve(strict=True)
    excluded = set()
    for item in root.iterdir():
        if re.fullmatch(r"(environments|interpreter|builds)-v[0-9]+", item.name):
            if not stat.S_ISDIR(item.lstat().st_mode):
                raise ValueError("Invalid UV environment bucket")
            excluded.add(item)
    archive = root / "archive-v0"
    if archive.exists() or archive.is_symlink():
        if not stat.S_ISDIR(archive.lstat().st_mode):
            raise ValueError("Invalid UV archive bucket")
        for item in archive.iterdir():
            if not stat.S_ISDIR(item.lstat().st_mode):
                continue
            marker = item / "pyvenv.cfg"
            if marker.exists() or marker.is_symlink():
                meta = marker.lstat()
                if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid():
                    raise ValueError("Invalid cached virtual environment marker")
                excluded.add(item)

    def ignore(directory, names):
        skipped = set()
        for name in names:
            path = Path(directory) / name
            if path in excluded:
                skipped.add(name)
            elif path.is_symlink():
                # Drop cache references to omitted virtual environments, not
                # arbitrary external links. Never traverse or copy the target.
                resolved = path.resolve()
                if any(resolved.is_relative_to(env) for env in excluded):
                    skipped.add(name)
        return skipped

    return ignore, len(excluded)


def uv_python_aliases(root):
    """Relocate only verified minor-version aliases to local CPython installs."""
    root = root.resolve(strict=True)
    aliases = {}
    for item in sorted(root.iterdir()):
        if not item.is_symlink():
            continue
        match = re.fullmatch(r"cpython-([0-9]+\.[0-9]+)-([a-z0-9_-]+)", item.name)
        if match is None:
            continue
        if item.lstat().st_uid != os.getuid():
            raise PermissionError("Invalid managed Python alias owner")
        target = item.resolve(strict=True)
        if (target.parent != root or not stat.S_ISDIR(target.lstat().st_mode)
                or target.stat().st_uid != os.getuid()
                or not re.fullmatch(r"cpython-" + re.escape(match[1]) +
                                    r"\.[0-9]+-" + re.escape(match[2]), target.name)):
            raise ValueError("Managed Python alias target is not a matching local installation: " + item.name)
        aliases[item.name] = target.name

    def ignore(directory, names):
        return set(aliases).intersection(names) if Path(directory) == root else set()

    return ignore, aliases


def inventory(root, *, independent=False, ignore=None):
    """Bound traversal, reject special files and escaping symlinks."""
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("Expected ordinary directory")
    root = root.resolve(strict=True)
    digest = hashlib.sha256()
    count = size = 0
    def fail_walk(error):
        raise error

    for directory, dirs, files in os.walk(root, followlinks=False, onerror=fail_walk):
        if ignore is not None:
            skipped = ignore(directory, dirs + files)
            dirs[:] = [name for name in dirs if name not in skipped]
            files = [name for name in files if name not in skipped]
        dirs.sort()
        files.sort()
        for name in sorted(dirs + files):
            path = Path(directory) / name
            meta = path.lstat()
            count += 1
            if count > MAX_ENTRIES or meta.st_uid != os.getuid() or meta.st_mode & 0o6000:
                raise ValueError("Unsafe or oversized dependency tree")
            relative = path.relative_to(root).as_posix()
            mode = stat.S_IMODE(meta.st_mode)
            if stat.S_ISLNK(meta.st_mode):
                target = os.readlink(path)
                if os.path.isabs(target) or not path.resolve().is_relative_to(root):
                    raise ValueError("Escaping dependency symlink: " + relative)
                record = [relative, "link", target]
            elif stat.S_ISDIR(meta.st_mode):
                record = [relative, "directory", mode]
            elif stat.S_ISREG(meta.st_mode):
                if independent and meta.st_nlink != 1:
                    raise ValueError("Dependency seed contains hardlinks")
                size += meta.st_size
                if size > MAX_BYTES:
                    raise ValueError("Dependency seed exceeds byte limit")
                h = hashlib.sha256()
                with path.open("rb") as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        h.update(chunk)
                record = [relative, "file", mode, meta.st_size, h.hexdigest()]
            else:
                raise ValueError("Special dependency file: " + relative)
            digest.update(json.dumps(record, ensure_ascii=True, separators=(",", ":")).encode() + b"\n")
    return {"sha256": digest.hexdigest(), "entries": count, "bytes": size}


def provision(destination, sources):
    """Run only by a trusted operator using explicitly reviewed local inputs."""
    if os.getuid() == 0:
        raise PermissionError("Rootless provisioning required")
    if set(sources) != set(LAYOUT):
        raise ValueError("All six dependency sources must be explicitly supplied")
    destination = Path(destination).absolute()
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    private_directory(destination.parent)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Seed already exists; choose a new destination")
    # Reject broad personal directories and accidental recursive copies.
    for key, relative in LAYOUT.items():
        source = Path(sources[key]).absolute()
        if source.name != Path(relative).name:
            raise ValueError("Expected a dedicated " + key + " source")
        resolved = source.resolve(strict=True)
        if (destination.resolve().is_relative_to(resolved)
                or resolved.is_relative_to(destination.resolve())):
            raise ValueError("Overlapping source and destination")
        if source.is_symlink():
            raise ValueError("Dependency source must not be a symlink")
    total = 0
    entries = 0
    for key in sorted(EXECUTABLES):
        executable = Path(sources[key])
        info = executable.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o6000 or not info.st_mode & 0o100
                or info.st_size > 128 * 1024**2):
            raise PermissionError("Invalid reviewed executable: " + key)
        total += info.st_size
        entries += 1
    uv_ignore, omitted_uv_environments = uv_cache_filter(Path(sources["uv_cache"]))
    python_ignore, python_aliases = uv_python_aliases(Path(sources["uv_python"]))
    filters = {"uv_cache": uv_ignore, "uv_python": python_ignore}
    for key in LAYOUT:
        if key in EXECUTABLES:
            continue
        summary = inventory(Path(sources[key]), ignore=filters.get(key))
        total += summary["bytes"]
        entries += summary["entries"]
        if total > MAX_BYTES or entries > MAX_ENTRIES:
            raise ValueError("Dependency seed exceeds limits")
    if shutil.disk_usage(destination.parent).free < total + 512 * 1024**2:
        raise OSError("Insufficient space to copy dependencies")
    with tempfile.TemporaryDirectory(prefix=".provision-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "seed"
        home = staged / "home"
        home.mkdir(mode=0o700, parents=True)
        staged.chmod(0o700)
        for key, relative in LAYOUT.items():
            target = home / relative
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if key in EXECUTABLES:
                shutil.copy2(Path(sources[key]), target)
                target.chmod(0o700)
            else:
                shutil.copytree(Path(sources[key]).resolve(strict=True), target, symlinks=True,
                                ignore=filters.get(key))
        for alias, target in python_aliases.items():
            (home / LAYOUT["uv_python"] / alias).symlink_to(target, target_is_directory=True)
        summary = inventory(home, independent=True)
        manifest = staged / "manifest.json"
        with manifest.open("x") as output:
            os.fchmod(output.fileno(), 0o600)
            json.dump({"version": 1, **summary}, output)
            output.flush()
            os.fsync(output.fileno())
        if destination.exists() or destination.is_symlink():
            raise FileExistsError("Seed already exists")
        staged.rename(destination)
    return {**summary, "omitted_uv_environment_entries": omitted_uv_environments,
            "relocated_python_aliases": len(python_aliases)}


def clone_seed(seed, run_home):
    """Copy, never mount the persistent seed. Integrity is local, not signed provenance."""
    private_directory(seed)
    private_directory(seed / "home")
    manifest = seed / "manifest.json"
    meta = manifest.lstat()
    if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
            or meta.st_mode & 0o077 or meta.st_nlink != 1 or meta.st_size > 4096):
        raise PermissionError("Invalid dependency manifest")
    expected = json.loads(manifest.read_text())
    source = seed / "home"
    if expected != {"version": 1, **inventory(source, independent=True)}:
        raise ValueError("Dependency seed integrity mismatch")
    private_directory(run_home)
    if any(run_home.iterdir()):
        raise ValueError("Disposable home must be empty")
    if shutil.disk_usage(run_home).free < expected["bytes"] + 512 * 1024**2:
        raise OSError("Insufficient space for disposable dependency copy")
    shutil.copytree(source, run_home, symlinks=True, dirs_exist_ok=True)
    if expected != {"version": 1, **inventory(run_home, independent=True)}:
        raise ValueError("Dependency copy integrity mismatch")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, required=True)
    for name in LAYOUT:
        parser.add_argument("--" + name.replace("_", "-"), type=Path, required=True)
    parser.add_argument("--confirm-reviewed-cache", action="store_true",
                        help="Confirm sources contain no private packages or credentials")
    args = parser.parse_args()
    if not args.confirm_reviewed_cache:
        parser.error("Review cache contents and explicitly confirm before copying")
    result = provision(args.destination, {name: getattr(args, name) for name in LAYOUT})
    print(json.dumps({"state": "seed_prepared", "dependency_cache_verified": False, **result}, indent=2))


if __name__ == "__main__":
    main()
