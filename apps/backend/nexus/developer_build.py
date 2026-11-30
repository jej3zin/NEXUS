"""Fixed offline Python bytecode artifact; never import or execute project source."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

MAX_ARTIFACT = 16 * 1024 * 1024

# This trusted program runs under the existing Bubblewrap/prlimit boundary.
# Read the exact Git archive without extracting it or following its links.
COMPILE_SCRIPT = r"""
import importlib.util
import json
import marshal
from pathlib import PurePosixPath
import struct
import sys
import tarfile
import zipfile

count = total = 0
seen = set()
with tarfile.open('/out/source.tar', 'r:') as source, zipfile.ZipFile('/out/bytecode.zip', 'x') as output:
    for entry in source:
        name = PurePosixPath(entry.name)
        if name.suffix != '.py':
            continue
        if not entry.isfile() or name.is_absolute() or '..' in name.parts or not name.parts:
            raise ValueError('Unsafe Python archive entry')
        if entry.size > 1024 * 1024 or count >= 512 or total + entry.size > 8 * 1024 * 1024:
            raise ValueError('Python source limit exceeded')
        target = str(name.with_suffix('.pyc'))
        if target in seen:
            raise ValueError('Duplicate Python archive entry')
        seen.add(target)
        with source.extractfile(entry) as handle:
            data = handle.read(entry.size + 1)
        if len(data) != entry.size:
            raise ValueError('Incomplete Python source')
        code = compile(data, str(name), 'exec', dont_inherit=True, optimize=0)
        # PEP 552 checked-hash pyc: magic, flags=3, source hash, marshalled code.
        payload = importlib.util.MAGIC_NUMBER + struct.pack('<I', 3) + importlib.util.source_hash(data) + marshal.dumps(code)
        output.writestr(zipfile.ZipInfo(target), payload)
        count += 1
        total += len(data)
    if count == 0:
        raise ValueError('No Python files in source archive')
print(json.dumps({'python': sys.version.split()[0], 'magic': importlib.util.MAGIC_NUMBER.hex(), 'files': count}))
"""


def fingerprint(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= MAX_ARTIFACT:
            raise ValueError("Invalid artifact")
        digest = hashlib.sha256()
        size = 0
        while chunk := handle.read(65536):
            size += len(chunk)
            if size > MAX_ARTIFACT:
                raise ValueError("Artifact exceeds size limit")
            digest.update(chunk)
        if size != info.st_size:
            raise ValueError("Artifact changed while hashing")
    return {"bytes": size, "sha256": digest.hexdigest()}


def build_manifest(directory, workspace, head, compiler):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", workspace) or not re.fullmatch(r"[0-9a-f]{40}", head):
        raise ValueError("Invalid build identity")
    if (not isinstance(compiler, dict) or set(compiler) != {"python", "magic", "files"}
            or not isinstance(compiler["python"], str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", compiler["python"])
            or not isinstance(compiler["magic"], str) or not re.fullmatch(r"[0-9a-f]{8}", compiler["magic"])
            or type(compiler["files"]) is not int or not 1 <= compiler["files"] <= 512):
        raise ValueError("Invalid compiler evidence")
    return {"version": 1, "kind": "python-bytecode", "workspace": workspace,
            "commit_sha": head, "compiler": compiler, "network": "disabled",
            "artifacts": {name: fingerprint(directory / name) for name in ("source.tar", "bytecode.zip")}}


def verify_build(directory, manifest):
    expected = build_manifest(directory, manifest["workspace"], manifest["commit_sha"], manifest["compiler"])
    if manifest != expected:
        raise ValueError("Artifact manifest mismatch")
    return expected
