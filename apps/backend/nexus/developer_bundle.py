"""Conservative Git bundle import: one explicitly selected branch, offline."""
import re

from nexus.developer_import import read_source_archive
from nexus.developer_patch import safe_path

SHA = re.compile(r"[0-9a-f]{40}")
BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,63}")


def bundle_head(data, branch):
    if not isinstance(branch, str) or not BRANCH.fullmatch(branch):
        raise ValueError("Unsupported branch name")
    if not isinstance(data, bytes) or not 0 < len(data) <= 16 * 1024 * 1024:
        raise ValueError("Invalid bundle size")
    # v2 implies SHA-1; incremental bundles require external prerequisites.
    header, separator, pack = data.partition(b"\n\n")
    if not separator or len(header) > 16384 or not pack.startswith(b"PACK"):
        raise ValueError("Invalid bundle header")
    lines = header.decode("ascii").split("\n")
    if lines[0] != "# v2 git bundle" or not 1 <= len(lines[1:]) <= 64:
        raise ValueError("Only bounded standalone v2 bundles are supported")
    refs = {}
    for line in lines[1:]:
        sha, sep, ref = line.partition(" ")
        if not sep or not SHA.fullmatch(sha) or ref in refs:
            raise ValueError("Invalid bundle reference or prerequisite")
        if ref != "HEAD" and not ref.startswith(("refs/heads/", "refs/tags/")):
            raise ValueError("Unsupported bundle reference")
        if any(ord(ch) < 33 or ord(ch) > 126 for ch in ref):
            raise ValueError("Invalid bundle reference")
        refs[ref] = sha
    try:
        return refs["refs/heads/" + branch]
    except KeyError as error:
        raise ValueError("Selected branch missing from bundle") from error


def read_bundle(path, branch):
    data, digest = read_source_archive(path)
    return data, digest, bundle_head(data, branch)


def validate_checkout_tree(output):
    """Reject unsafe or oversized selected trees before checkout."""
    if not isinstance(output, str) or not output.endswith("\0"):
        raise ValueError("Invalid checkout tree")
    entries = output[:-1].split("\0")
    if not 1 <= len(entries) <= 512:
        raise ValueError("Checkout entry limit exceeded")
    seen = set()
    total = 0
    for entry in entries:
        meta, sep, path = entry.partition("\t")
        fields = meta.split()
        if (not sep or len(fields) != 4 or fields[0] not in {"100644", "100755"}
                or fields[1] != "blob" or not SHA.fullmatch(fields[2]) or not fields[3].isdigit()):
            raise ValueError("Unsupported checkout entry")
        safe_path(path)
        if path in seen or len(path.split("/")) > 16:
            raise ValueError("Duplicate or deep checkout path")
        seen.add(path)
        size = int(fields[3])
        total += size
        if size > 1024 * 1024 or total > 8 * 1024 * 1024:
            raise ValueError("Checkout size limit exceeded")
    return {"files": len(entries), "bytes": total}
