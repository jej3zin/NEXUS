"""Static readiness checks inside the proposed sandbox filesystem.

No package installation, imports, command execution, or proof of dependency
integrity. Trusted, stable rootfs and workspace provisioning is still required.
"""
from collections import deque
from pathlib import Path
import os
import stat

from nexus.selfdev_validation_plan import CHECKS


def _resolve(rootfs, workspace, name):
    """Resolve symlinks using virtual sandbox paths, not host absolute paths."""
    pending = deque(name.split('/'))
    resolved = []
    links = 0
    while pending:
        part = pending.popleft()
        if part in ('', '.'):
            continue
        if part == '..':
            if not resolved:
                raise ValueError('Path outside sandbox')
            resolved.pop()
            continue
        resolved.append(part)
        if resolved[0] in ('proc', 'dev', 'tmp'):
            raise ValueError('Transient mount is not a dependency source')
        path = (workspace.joinpath(*resolved[1:]) if resolved[0] == 'workspace'
                else rootfs.joinpath(*resolved))
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            links += 1
            if links > 40:
                raise ValueError('Too many dependency links')
            target = os.readlink(path)
            resolved.pop()
            if target.startswith('/'):
                resolved.clear()
            pending.extendleft(reversed(target.split('/')))
        elif pending and not stat.S_ISDIR(info.st_mode):
            raise ValueError('Invalid dependency directory')
    if not resolved:
        raise ValueError('Expected dependency path')
    final = (workspace.joinpath(*resolved[1:]) if resolved[0] == 'workspace'
             else rootfs.joinpath(*resolved))
    return final.lstat()


def missing_dependencies(name, *, rootfs, workspace):
    """Return missing/unsafe fixed markers; empty does not attest integrity."""
    check = next((c for c in CHECKS if c.name == name), None)
    if check is None:
        raise ValueError('Unknown validation check')
    rootfs, workspace = Path(rootfs), Path(workspace)
    base = '/workspace/' + check.cwd + '/'
    if check.category == 'backend':
        required = [(base + 'pyproject.toml', 'file'), (base + 'uv.lock', 'file'),
                    (base + '.venv/pyvenv.cfg', 'file'), (base + check.argv[0], 'exe')]
    elif check.category == 'frontend':
        required = [(base + 'package.json', 'file'), (base + 'package-lock.json', 'file'),
                    (base + check.argv[0], 'exe'), ('/usr/bin/node', 'exe')]
    else:
        required = [(base + 'Cargo.toml', 'file'), (base + 'Cargo.lock', 'file'),
                    ('/workspace/.cargo-cache', 'dir'), ('/usr/bin/cargo', 'exe'),
                    ('/usr/bin/rustc', 'exe')]
    missing = []
    for path, kind in required:
        try:
            info = _resolve(rootfs, workspace, path)
            valid = (stat.S_ISDIR(info.st_mode) if kind == 'dir' else
                     stat.S_ISREG(info.st_mode) and (kind != 'exe' or bool(info.st_mode & 0o111)))
        except (OSError, ValueError):
            valid = False
        if not valid:
            missing.append(path)
    return tuple(missing)
