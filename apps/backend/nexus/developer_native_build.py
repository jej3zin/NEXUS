"""Fixed Linux C build and portable package; no install or execution."""
import hashlib
import io
import json
import platform
import re
import struct
import tarfile

from nexus.developer_build import fingerprint

MAX_SOURCE = 256 * 1024
CC = ("/usr/bin/cc", "-x", "c", "-std=c17", "-O2", "-Wall", "-Wextra", "-o", "/out/program", "-")


def source_bytes(text, blob, size):
    if not isinstance(text, str) or not re.fullmatch(r"[0-9a-f]{40}", blob):
        raise ValueError("Invalid source identity")
    raw = text.encode("utf-8")
    if not 0 < len(raw) <= MAX_SOURCE or len(raw) != size or b"\0" in raw:
        raise ValueError("Unsupported C source")
    actual = hashlib.sha1(b"blob " + str(size).encode() + b"\0" + raw).hexdigest()
    if actual != blob:
        raise ValueError("Source blob mismatch")
    return raw


def elf_arch(path):
    fingerprint(path)
    with path.open("rb") as handle:
        header = handle.read(64)
    if len(header) != 64 or header[:7] != b"\x7fELF\x02\x01\x01":
        raise ValueError("Expected 64-bit little-endian ELF")
    kind, machine = struct.unpack_from("<HH", header, 16)
    arch = {62: "x86_64", 183: "aarch64"}.get(machine)
    if kind not in {2, 3} or arch != platform.machine():
        raise ValueError("Unsupported native executable")
    return arch


def package_native(directory, workspace, head, blob, compiler, log, *, sources=None):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", workspace) or not all(re.fullmatch(r"[0-9a-f]{40}", v) for v in (head, blob)):
        raise ValueError("Invalid build identity")
    if not isinstance(compiler, str) or not compiler.strip() or len(compiler.encode()) > 4096:
        raise ValueError("Invalid compiler evidence")
    if not isinstance(log, str) or len(log.encode()) > 1048576:
        raise ValueError("Invalid build log")
    arch = elf_arch(directory / "program")
    binary = (directory / "program").read_bytes()
    with tarfile.open(directory / "package.tar", "x") as archive:
        entry = tarfile.TarInfo("bin/program")
        entry.size = len(binary)
        entry.mode = 0o755
        archive.addfile(entry, io.BytesIO(binary))
    (directory / "build.log").write_text(log or "Compiler exited successfully with no output.\n", encoding="utf-8")
    manifest = {"version": 1, "kind": "linux-c-portable", "workspace": workspace,
                "commit_sha": head, "source_blob": blob, "architecture": arch,
                "compiler": compiler, "argv": list(CC), "network": "disabled",
                "artifacts": {name: fingerprint(directory / name) for name in ("program", "package.tar", "build.log")}}
    if sources is not None:
        from nexus.developer_multifile import compiler_argv
        manifest.update(version=2, sources=sources, argv=compiler_argv(sources))
        if next(entry["blob"] for entry in sources if entry["path"] == "main.c") != blob:
            raise ValueError("Main source identity mismatch")
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def verify_native(directory, manifest):
    if not isinstance(manifest, dict) or manifest.get("version") not in {1, 2} or manifest.get("kind") != "linux-c-portable":
        raise ValueError("Unsupported manifest")
    expected_argv = list(CC)
    if manifest["version"] == 2:
        from nexus.developer_multifile import compiler_argv
        sources = manifest.get("sources")
        expected_argv = compiler_argv(sources)
        if next(entry["blob"] for entry in sources if entry["path"] == "main.c") != manifest.get("source_blob"):
            raise ValueError("Main source identity mismatch")
    if manifest.get("architecture") != elf_arch(directory / "program") or manifest.get("argv") != expected_argv:
        raise ValueError("Native build metadata mismatch")
    actual = {name: fingerprint(directory / name) for name in ("program", "package.tar", "build.log")}
    if manifest.get("artifacts") != actual:
        raise ValueError("Native artifact digest mismatch")
    with tarfile.open(directory / "package.tar", "r:") as archive:
        entries = archive.getmembers()
        if len(entries) != 1 or entries[0].name != "bin/program" or not entries[0].isfile() or entries[0].mode != 0o755:
            raise ValueError("Invalid native package contents")
        with archive.extractfile(entries[0]) as handle:
            if hashlib.sha256(handle.read()).hexdigest() != actual["program"]["sha256"]:
                raise ValueError("Packaged executable mismatch")
    return manifest
