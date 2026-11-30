"""Bounded, immutable C source set for the offline native build."""
import re
from nexus.developer_native_build import source_bytes
from nexus.developer_patch import safe_path

MAX_FILES = 32
MAX_TOTAL = 2 * 1024 * 1024
SHA = re.compile(r"[0-9a-f]{40}")


def source_set(tree):
    """Select root C/H files and C/H under src or include; require main.c."""
    if not isinstance(tree, str) or not tree.endswith("\0"):
        raise ValueError("Invalid Git tree")
    entries = []
    for line in tree[:-1].split("\0"):
        meta, sep, path = line.partition("\t")
        if not sep:
            raise ValueError("Invalid Git tree entry")
        if not path.endswith((".c", ".h")):
            continue
        if "/" in path and not path.startswith(("src/", "include/")):
            continue
        safe_path(path)
        fields = meta.split()
        if len(fields) != 4 or fields[:2] != ["100644", "blob"] or not SHA.fullmatch(fields[2]) or not fields[3].isdigit():
            raise ValueError("Unsupported C source entry")
        entries.append({"path": path, "blob": fields[2], "bytes": int(fields[3])})
    validate_sources(entries)
    return sorted(entries, key=lambda entry: entry["path"])


def validate_sources(entries):
    if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_FILES:
        raise ValueError("Source count limit exceeded")
    seen = set()
    total = 0
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"path", "blob", "bytes"}:
            raise ValueError("Invalid source metadata")
        path, blob, size = entry["path"], entry["blob"], entry["bytes"]
        if not isinstance(path, str) or not isinstance(blob, str):
            raise ValueError("Invalid source identity")
        safe_path(path)
        if (not path.endswith((".c", ".h")) or
                ("/" in path and not path.startswith(("src/", "include/"))) or
                len(path.split("/")) > 8 or path in seen or not SHA.fullmatch(blob)
                or type(size) is not int or not 0 < size <= 256 * 1024):
            raise ValueError("Invalid or duplicate source")
        total += size
        seen.add(path)
    if "main.c" not in seen or total > MAX_TOTAL:
        raise ValueError("Missing main.c or source size limit exceeded")


def compiler_argv(entries):
    validate_sources(entries)
    return ["/usr/bin/cc", "-std=c17", "-O2", "-Wall", "-Wextra",
            "-I/workspace", "-I/workspace/include", "-o", "/out/program",
            *["/workspace/" + entry["path"] for entry in sorted(entries, key=lambda e: e["path"])
              if entry["path"].endswith(".c")]]


def stage_sources(directory, entries, read_blob, check):
    validate_sources(entries)
    if any(directory.iterdir()):
        raise ValueError("Source staging must be empty")
    for entry in entries:
        check()
        raw = source_bytes(read_blob(entry["blob"]), entry["blob"], entry["bytes"])
        target = directory / entry["path"]
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(raw)
    check()
