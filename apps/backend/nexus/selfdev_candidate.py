"""Materialize bounded text edits in a fresh private source snapshot.

The trusted caller supplies reviewed source bytes, manifest and scope. Edits
may originate from a model but have no execution authority. No Git commit,
model invocation, import, shell, installation or approval occurs here.
"""
from hashlib import sha256
import os
from pathlib import Path
import tempfile

from nexus.selfdev_correction import _manifest, _digest
from nexus.selfdev_snapshot import _directory, _read_verified
from nexus.selfdev_startup_integrity import MAX_FILE_BYTES, MAX_TOTAL_BYTES, _relative, inspect_manifest

ACTION = 'selfdev.correction.materialize'
MAX_EDITS = 20
MAX_TEXT_BYTES = 256 * 1024
MAX_EDIT_BYTES = 2 * 1024 * 1024
SUFFIXES = frozenset({'.py', '.rs', '.ts', '.tsx', '.js', '.jsx', '.css'})


def _edits(edits, manifest, allowed_paths):
    if not isinstance(edits, list) or not 1 <= len(edits) <= MAX_EDITS:
        raise ValueError('Expected bounded nonempty edit list')
    result = {}
    remaining = MAX_EDIT_BYTES
    for item in edits:
        if not isinstance(item, dict) or set(item) != {'path', 'before', 'after'}:
            raise ValueError('Invalid edit fields')
        name = item['path']
        _relative(name)
        if name not in manifest or name not in allowed_paths or Path(name).suffix not in SUFFIXES:
            raise PermissionError('Edit outside approved source scope')
        if name in result:
            raise ValueError('One edit per file required')
        values = []
        for key in ('before', 'after'):
            value = item[key]
            if not isinstance(value, str) or '\x00' in value or len(value) > MAX_TEXT_BYTES:
                raise ValueError('Expected bounded text')
            data = value.encode('utf-8')
            remaining -= len(data)
            if len(data) > MAX_TEXT_BYTES or remaining < 0:
                raise ValueError('Edit budget exceeded')
            values.append(data)
        if not values[0] or values[0] == values[1]:
            raise ValueError('Expected a nonempty distinct original fragment')
        result[name] = tuple(values)
    return result


def materialize_candidate(guardian, *, source, destination, manifest, allowed_paths, edits):
    """Return a source-only candidate and its manifest, not a revision or grant.

    Source and destination must be stable under independent maintenance control.
    A failed operation may leave private staging, but returns no candidate.
    """
    guardian.require(ACTION)
    if os.getresuid()[0] == 0 or os.getresuid() != (os.getuid(),) * 3:
        raise PermissionError('Independent non-root identity required')
    source, destination = _directory(source), _directory(destination)
    if source == destination or source in destination.parents or destination in source.parents:
        raise ValueError('Separate source and destination required')
    info = destination.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError('Private candidate destination required')
    base = _manifest(manifest)
    changes = _edits(edits, base, allowed_paths)
    root = Path(tempfile.mkdtemp(prefix='candidate-', dir=destination))
    remaining, output_remaining = MAX_TOTAL_BYTES, MAX_TOTAL_BYTES
    candidate = {}
    root_fd = os.open(source, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name, expected in sorted(base.items()):
            guardian.require(ACTION)
            parts = _relative(name)
            data = _read_verified(root_fd, parts, expected, remaining)
            remaining -= len(data)
            if name in changes:
                before, after = changes[name]
                data.decode('utf-8')
                if b'\x00' in data or data.find(before) < 0 or data.find(before, data.find(before) + 1) >= 0:
                    raise ValueError('Original fragment must occur exactly once')
                data = data.replace(before, after, 1)
                data.decode('utf-8')
            output_remaining -= len(data)
            if len(data) > MAX_FILE_BYTES or output_remaining < 0:
                raise ValueError('Candidate output exceeds budget')
            target = root.joinpath(*parts)
            target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'wb') as output:
                output.write(data)
            candidate[name] = sha256(data).hexdigest()
    finally:
        os.close(root_fd)
    guardian.require(ACTION)
    if not inspect_manifest(root, candidate)['all_listed_files_match']:
        raise ValueError('Candidate verification failed')
    guardian.require(ACTION)
    return dict(root=root, manifest=candidate, manifest_sha256=_digest(candidate),
                base_manifest_sha256=_digest(base), paths=sorted(changes),
                revision=None, executed=False, approved=False)
