"""Compile exact reviewed Python sources offline, without importing project code."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tarfile
import tempfile
import time
import zipfile
import zlib

from nexus.developer_access import managed_operation
from nexus.developer_import import _sync_directory
from nexus.developer_patch import NAME, SHA, digest, safe_path, snapshot
from nexus.developer_sandbox import _execute_command, file_size_limit, workspace_lock
from nexus.developer_workspace import OID, loose_objects
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write
from nexus.local_update_state import inventory

ACTION = "developer.build.python"
MAX_ARTIFACT = 16 * 1024**2

# Fixed trusted compiler program; source bytes are compiled, never executed.
COMPILE_SCRIPT = r"""
import importlib.util, json, marshal, struct, sys, tarfile, zipfile
from pathlib import PurePosixPath
count = total = 0
seen = set()
with tarfile.open('/workspace/source.tar', 'r:') as source, zipfile.ZipFile('/out/bytecode.zip', 'x') as output:
    for entry in source:
        name = PurePosixPath(entry.name)
        if name.suffix != '.py':
            continue
        if not entry.isfile() or name.is_absolute() or '..' in name.parts:
            raise ValueError('Invalid Python source entry')
        if entry.size > 1024**2 or count >= 256 or total + entry.size > 8*1024**2:
            raise ValueError('Python source budget exceeded')
        target = str(name.with_suffix('.pyc'))
        if target in seen:
            raise ValueError('Duplicate Python source')
        seen.add(target)
        with source.extractfile(entry) as stream:
            data = stream.read(entry.size + 1)
        if len(data) != entry.size:
            raise ValueError('Incomplete Python source')
        code = compile(data, str(name), 'exec', dont_inherit=True, optimize=0)
        payload = importlib.util.MAGIC_NUMBER + struct.pack('<I', 3) + importlib.util.source_hash(data) + marshal.dumps(code)
        output.writestr(zipfile.ZipInfo(target), payload)
        count += 1
        total += len(data)
    if not count:
        raise ValueError('No Python sources')
print(json.dumps({'python': sys.version.split()[0], 'magic': importlib.util.MAGIC_NUMBER.hex(), 'files': count}))
"""


def exact_commit_files(objects, head, files, check):
    """Compare bounded, already validated loose Git objects to reviewed bytes."""
    def get(oid, kind):
        check()
        if not OID.fullmatch(oid):
            raise ValueError("Invalid Git object reference")
        try:
            raw = zlib.decompress(objects[oid[:2] + "/" + oid[2:]])
        except KeyError as exc:
            raise ValueError("Missing Git object") from exc
        header, _, body = raw.partition(b"\0")
        if header != kind + b" " + str(len(body)).encode():
            raise ValueError("Unexpected Git object kind")
        return body
    commit = get(head, b"commit")
    first = commit.split(b"\n", 1)[0]
    if not first.startswith(b"tree "):
        raise ValueError("Missing commit tree")
    tree = first[5:].decode("ascii")
    observed = {}
    pending = [(tree, "")]
    count = 0
    while pending:
        node, prefix = pending.pop()
        data = get(node, b"tree")
        if len(data) == 0:
            raise ValueError("Empty Git subtree")
        names = set()
        while data:
            check()
            count += 1
            if count > 256:
                raise ValueError("Git tree exceeds entry budget")
            entry, sep, remainder = data.partition(b"\0")
            if not sep or len(remainder) < 20:
                raise ValueError("Malformed Git tree")
            mode, sep, raw_name = entry.partition(b" ")
            name = raw_name.decode("ascii")
            if not sep or "/" in name or name in names:
                raise ValueError("Invalid Git tree entry")
            names.add(name)
            path = safe_path(prefix + name)
            blob = remainder[:20].hex()
            data = remainder[20:]
            if mode == b"40000":
                pending.append((blob, path + "/"))
            elif mode == b"100644":
                if path in observed or path not in files or get(blob, b"blob") != files[path]:
                    raise PermissionError("Commit tree differs from reviewed source")
                observed[path] = True
            else:
                raise ValueError("Unsupported Git tree entry mode")
    if set(observed) != set(files):
        raise PermissionError("Commit tree differs from reviewed source")
    return tree


def source_archive(files, dirs):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(dirs):
            entry = tarfile.TarInfo(path)
            entry.type = tarfile.DIRTYPE
            entry.mode = 0o700
            tar.addfile(entry)
        for path, data in sorted(files.items()):
            entry = tarfile.TarInfo(path)
            entry.size = len(data)
            entry.mode = 0o600
            tar.addfile(entry, io.BytesIO(data))
    raw = stream.getvalue()
    if len(raw) > MAX_ARTIFACT:
        raise ValueError("Source archive too large")
    return raw


def compiler_boundary(source, output, *, artifact=True):
    _canonical(source, True)
    _canonical(output, True)
    if source == output or source.is_relative_to(output) or output.is_relative_to(source):
        raise ValueError("Compiler source and output must be separate")
    return ("/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
            "--cap-drop", "ALL", "--clearenv", "--setenv", "PATH", "/usr/bin",
            "--setenv", "HOME", "/tmp", "--setenv", "LC_ALL", "C",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
            "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--ro-bind", str(source), "/workspace", "--bind", str(output), "/out",
            "--chdir", "/workspace", "/usr/bin/prlimit", "--as=1073741824",
            "--cpu=30", f"--fsize={file_size_limit(artifact=artifact)}", "--nofile=128", "--core=0",
            "--nproc=64", "--")


def compiler_command(source, output):
    return (*compiler_boundary(source, output), "/usr/bin/python", "-I", "-B", "-c", COMPILE_SCRIPT)


def fingerprint(directory, name):
    path = directory / name
    _canonical(path)
    raw = _read(directory, name, MAX_ARTIFACT)
    if not raw:
        raise ValueError("Empty build artifact")
    return {"bytes": len(raw), "sha256": digest(raw)}


def verify_zip(directory, names, compiler):
    _canonical(directory / "bytecode.zip")
    raw = _read(directory, "bytecode.zip", MAX_ARTIFACT)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if (sorted(entry.filename for entry in entries) != sorted(names)
                or compiler["files"] != len(entries)
                or sum(entry.file_size for entry in entries) > MAX_ARTIFACT):
            raise ValueError("Unexpected bytecode contents")
        for entry in entries:
            if entry.compress_type != zipfile.ZIP_STORED or entry.is_dir() or entry.file_size < 16:
                raise ValueError("Invalid bytecode entry")
            with archive.open(entry) as stream:
                if stream.read(8) != bytes.fromhex(compiler["magic"]) + b"\x03\0\0\0":
                    raise ValueError("Invalid checked-hash bytecode header")
        if archive.testzip() is not None:
            raise ValueError("Corrupt bytecode archive")


def verify_build(directory, expected_manifest):
    """Check stored artifact integrity; expected digest must come from independent review."""
    directory = Path(directory)
    _canonical(directory, True)
    _canonical(directory / "manifest.json")
    raw = _read(directory, "manifest.json", 1024**2)
    if digest(raw) != expected_manifest:
        raise PermissionError("Build manifest digest mismatch")
    doc = json.loads(raw)
    if (not isinstance(doc, dict) or doc.get("kind") != "python-bytecode"
            or doc.get("version") != 1 or doc.get("installed") is not False
            or doc.get("artifacts") != {name: fingerprint(directory, name)
                                       for name in ("source.tar", "bytecode.zip")}):
        raise ValueError("Build artifact manifest mismatch")
    if {p.name for p in directory.iterdir()} != {"manifest.json", "source.tar", "bytecode.zip"}:
        raise ValueError("Unexpected build artifact entry")
    return doc


def build_python(root, guardian, workspace_name, head, source_name, receipt_sha,
                 build_name, *, confirm):
    if (not all(isinstance(n, str) and NAME.fullmatch(n)
                for n in (workspace_name, source_name, build_name))
            or not isinstance(head, str) or not OID.fullmatch(head)
            or not isinstance(receipt_sha, str) or not SHA.fullmatch(receipt_sha)):
        raise ValueError("Invalid build identity")
    root = Path(root)
    imports, workspaces = root / "source-imports", root / "workspaces"
    draft, work = imports / source_name, workspaces / workspace_name
    builds = root / "developer-builds"
    target = builds / build_name
    with managed_operation(root, guardian, approval_action=ACTION) as check, workspace_lock(imports), workspace_lock(workspaces):
        files, dirs = snapshot(draft, receipt_sha, check)
        objects = loose_objects(work, head, check)
        tree = exact_commit_files(objects, head, files, check)
        names = [str(Path(path).with_suffix(".pyc")) for path in files if path.endswith(".py")]
        if not names:
            raise ValueError("No Python sources")
        dir_sha = digest(json.dumps(dirs, separators=(",", ":")).encode())
        scope = f"python-build:{workspace_name}:{head}:{tree}:{source_name}:{receipt_sha}:{dir_sha}:{build_name}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit build confirmation required")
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
            with tempfile.TemporaryDirectory(prefix=".developer-build-", dir=manager) as temp:
                source, output = Path(temp) / "source", Path(temp) / "output"
                source.mkdir(mode=0o700)
                output.mkdir(mode=0o700)
                archive = source_archive(files, dirs)
                _write(source, "source.tar", archive)
                result = _execute_command(compiler_command(source, output), Path(temp),
                                          check, time.monotonic() + 60, artifact=True)
                if result["exit_code"] != 0:
                    raise ValueError("Python compilation failed")
                compiler = json.loads(result["log"])
                if (not isinstance(compiler, dict) or set(compiler) != {"python", "magic", "files"}
                        or not isinstance(compiler["python"], str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", compiler["python"])
                        or not isinstance(compiler["magic"], str) or not re.fullmatch(r"[0-9a-f]{8}", compiler["magic"])
                        or type(compiler["files"]) is not int or compiler["files"] != len(names)):
                    raise ValueError("Invalid compiler evidence")
                if {p.name for p in output.iterdir()} != {"bytecode.zip"}:
                    raise ValueError("Unexpected compiler output")
                verify_zip(output, names, compiler)
                _write(output, "source.tar", archive)
                manifest = {"version": 1, "kind": "python-bytecode", "workspace": workspace_name,
                            "commit_sha": head, "tree_sha": tree, "source": source_name,
                            "source_receipt_sha256": receipt_sha, "directory_sha256": dir_sha,
                            "compiler": compiler, "network": "disabled", "installed": False,
                            "artifacts": {name: fingerprint(output, name)
                                          for name in ("source.tar", "bytecode.zip")}}
                encoded = (json.dumps(manifest, sort_keys=True) + "\n").encode()
                _write(output, "manifest.json", encoded)
                manifest_sha = digest(encoded)
                verify_build(output, manifest_sha)
                fd = os.open(output / "bytecode.zip", os.O_RDONLY | os.O_NOFOLLOW)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
                _sync_directory(output)
                if snapshot(draft, receipt_sha, check) != (files, dirs) or loose_objects(work, head, check) != objects:
                    raise PermissionError("Build inputs changed")
                inventory(state, prepared=(output, target.relative_to(state).as_posix()))
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    if os.path.lexists(target):
                        raise FileExistsError("Build destination already exists")
                    os.rename(output, target)
                    _sync_directory(builds)
                check()
                return {"build": build_name, "manifest_sha256": manifest_sha, **manifest}
