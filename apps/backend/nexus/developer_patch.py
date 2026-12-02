"""Restricted textual Git patches for human-approved index staging."""
import hashlib
import os
import re
import stat

MAX_PATCH = 256 * 1024
PATH = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
HEADER = re.compile(r"diff --git a/(\S+) b/(\S+)")
INDEX = re.compile(r"index [0-9a-f]{4,40}\.\.[0-9a-f]{4,40}(?: 100644)?")
HUNK = re.compile(r"@@ -[0-9]+(?:,[0-9]+)? \+[0-9]+(?:,[0-9]+)? @@(?: .*)?")


def safe_path(path):
    if len(path) > 512 or not PATH.fullmatch(path):
        raise ValueError("Unsupported patch path")
    if any(part in {".", ".."} or part.casefold() == ".git" for part in path.split("/")):
        raise ValueError("Unsafe patch path")


def inspect_patch(data):
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_PATCH:
        raise ValueError("Invalid patch size")
    text = data.decode("utf-8")
    if not text.endswith("\n") or any(ord(ch) < 32 and ch not in "\n\t" or ord(ch) == 127 for ch in text):
        raise ValueError("Patch must be plain UTF-8 text")
    files = []
    sections = []
    for line in text[:-1].split("\n"):
        if line.startswith("diff --git "):
            sections.append([line])
        elif sections:
            sections[-1].append(line)
        else:
            raise ValueError("Expected Git diff header")
    if not 1 <= len(sections) <= 64:
        raise ValueError("Invalid patch file count")
    for lines in sections:
        match = HEADER.fullmatch(lines[0])
        if not match or match[1] != match[2]:
            raise ValueError("Renames and quoted paths are unsupported")
        path = match[1]
        safe_path(path)
        if path in files:
            raise ValueError("Duplicate patch path")
        files.append(path)
        pos = 1
        mode = None
        if pos < len(lines) and lines[pos] in {"new file mode 100644", "deleted file mode 100644"}:
            mode = lines[pos]
            pos += 1
        if pos < len(lines) and INDEX.fullmatch(lines[pos]):
            pos += 1
        old = "/dev/null" if mode == "new file mode 100644" else "a/" + path
        new = "/dev/null" if mode == "deleted file mode 100644" else "b/" + path
        if lines[pos:pos+2] != ["--- " + old, "+++ " + new]:
            raise ValueError("Unsupported patch metadata")
        pos += 2
        if pos >= len(lines) or not HUNK.fullmatch(lines[pos]):
            raise ValueError("Expected textual patch hunk")
        for line in lines[pos:]:
            if HUNK.fullmatch(line) or line.startswith(("+", "-", " ")) or line == r"\ No newline at end of file":
                continue
            raise ValueError("Unsupported patch hunk")
    return files


def read_patch(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_PATCH:
            raise ValueError("Invalid patch file")
        data = handle.read(MAX_PATCH + 1)
        if len(data) != info.st_size:
            raise ValueError("Patch changed while reading")
    return data, hashlib.sha256(data).hexdigest(), inspect_patch(data)
