"""Check the exact source layout of a fresh disposable validation workspace.

The one permitted dependency subtree is verified separately against its catalog.
This is a prelaunch inventory, not a proof of Git completeness or runtime identity.
"""
import os
from pathlib import PurePosixPath
import stat

from nexus.selfdev_dependency_manifest import PREFIXES
from nexus.selfdev_startup_integrity import MAX_FILES, _relative

MAX_DEPTH = 64
MAX_ENTRIES = MAX_FILES * 16


def verify_workspace_scope(workspace, category, manifest, *, authorize):
    authorize()
    if category not in PREFIXES or not isinstance(manifest, dict) or not 1 <= len(manifest) <= MAX_FILES:
        raise ValueError('Expected bounded workspace scope')
    dependency = PurePosixPath(PREFIXES[category]).parts
    files, directories = set(), set()
    for name in manifest:
        parts = _relative(name)
        if len(parts) > MAX_DEPTH or any(p.startswith('.') or p in {'node_modules', 'target', '__pycache__', 'dist'} for p in parts):
            raise ValueError('Unexpected generated or private source path')
        files.add(parts)
        directories.update(parts[:i] for i in range(1, len(parts)))
    directories.update(dependency[:i] for i in range(1, len(dependency)+1))
    seen = set()
    count = 0
    root = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        device = os.fstat(root).st_dev

        def walk(fd, parent):
            nonlocal count
            with os.scandir(fd) as entries:
                for entry in entries:
                    count += 1
                    if count > MAX_ENTRIES:
                        raise ValueError('Workspace inventory limit exceeded')
                    if count % 128 == 0:
                        authorize()
                    path = (*parent, entry.name)
                    info = entry.stat(follow_symlinks=False)
                    if info.st_dev != device or info.st_mode & 0o7000:
                        raise ValueError('Unexpected workspace device or special mode')
                    if stat.S_ISDIR(info.st_mode) and path in directories:
                        # The exact dependency tree is checked by verify_dependencies.
                        if path == dependency:
                            continue
                        child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                        try:
                            current = os.fstat(child)
                            if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
                                raise ValueError('Workspace directory changed')
                            walk(child, path)
                        finally:
                            os.close(child)
                    elif stat.S_ISREG(info.st_mode) and path in files and info.st_nlink == 1:
                        seen.add(path)
                    else:
                        raise ValueError('Unexpected workspace entry')
        walk(root, ())
        if seen != files:
            raise ValueError('Missing workspace source')
        authorize()
    finally:
        os.close(root)
