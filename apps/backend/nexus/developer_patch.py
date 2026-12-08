"""Exact textual patches on independent non-executable Developer drafts.

Supports exact modifications, creation and deletion of newline-terminated
UTF-8 files. No fuzzy matching, binary patches or Git execution.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from nexus.developer_access import managed_operation
from nexus.developer_import import MAX_FILE, MAX_TOTAL, _sync_directory
from nexus.developer_sandbox import workspace_lock
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write
from nexus.local_update_state import inventory

ACTION = "developer.source.patch"
MAX_PATCH = 256 * 1024
NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
SHA = re.compile(r"[0-9a-f]{64}")
PATH = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
HEADER = re.compile(r"diff --git a/(\S+) b/(\S+)")
INDEX = re.compile(r"index [0-9a-f]{4,40}\.\.[0-9a-f]{4,40}(?: 100644)?")
HUNK = re.compile(r"@@ -([0-9]{1,7})(?:,([0-9]{1,7}))? \+([0-9]{1,7})(?:,([0-9]{1,7}))? @@(?: .*)?")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe_path(value):
    if (not isinstance(value, str) or len(value) > 512 or not PATH.fullmatch(value)
            or len(value.split("/")) > 16
            or any(part in {".", ".."} or part.casefold() == ".git" for part in value.split("/"))):
        raise ValueError("Unsupported patch path")
    return value


def text_lines(data):
    text = data.decode("utf-8")
    if ((text and not text.endswith("\n"))
            or any(ord(c) < 32 and c not in "\n\t" or ord(c) == 127 for c in text)):
        raise ValueError("Only newline-terminated UTF-8 text is supported")
    return text[:-1].split("\n") if text else []


def apply_exact(data, originals, check):
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_PATCH:
        raise ValueError("Invalid patch size")
    lines = text_lines(data)
    sections = []
    for line in lines:
        if line.startswith("diff --git "):
            sections.append([line])
        elif sections:
            sections[-1].append(line)
        else:
            raise ValueError("Expected Git diff header")
    if not 1 <= len(sections) <= 64:
        raise ValueError("Invalid patch file count")
    changed = {}
    for section in sections:
        check()
        header = HEADER.fullmatch(section[0])
        if not header or header[1] != header[2]:
            raise ValueError("Rename or unsupported diff header")
        path = safe_path(header[1])
        if path in changed:
            raise ValueError("Duplicate patch path")
        position = 1
        mode = "modify"
        if position < len(section) and section[position] in {"new file mode 100644", "deleted file mode 100644"}:
            mode = "create" if section[position].startswith("new") else "delete"
            position += 1
        if (mode == "create") == (path in originals):
            raise ValueError("Patch operation does not match source existence")
        if position < len(section) and INDEX.fullmatch(section[position]):
            position += 1
        old_path = "/dev/null" if mode == "create" else "a/" + path
        new_path = "/dev/null" if mode == "delete" else "b/" + path
        if section[position:position+2] != ["--- " + old_path, "+++ " + new_path]:
            raise ValueError("Unsupported patch metadata")
        position += 2
        original = text_lines(originals.get(path, b""))
        output = []
        cursor = 0
        hunks = 0
        while position < len(section):
            check()
            hunk = HUNK.fullmatch(section[position])
            if not hunk:
                raise ValueError("Expected textual patch hunk")
            old_start, old_count, new_start, new_count = (
                int(hunk[1]), int(hunk[2] or "1"), int(hunk[3]), int(hunk[4] or "1"))
            old_index = old_start - (1 if old_count else 0)
            new_index = new_start - (1 if new_count else 0)
            if not cursor <= old_index <= len(original):
                raise ValueError("Patch offset mismatch")
            output.extend(original[cursor:old_index])
            cursor = old_index
            if new_index != len(output):
                raise ValueError("Patch new offset mismatch")
            position += 1
            consumed = produced = 0
            while position < len(section) and not HUNK.fullmatch(section[position]):
                check()
                line = section[position]
                if not line or line[0] not in " +-":
                    raise ValueError("Unsupported patch hunk")
                if line[0] in " -":
                    if cursor >= len(original) or original[cursor] != line[1:]:
                        raise ValueError("Patch context mismatch")
                    cursor += 1
                    consumed += 1
                if line[0] in " +":
                    output.append(line[1:])
                    produced += 1
                position += 1
            if (consumed, produced) != (old_count, new_count) or not (consumed or produced):
                raise ValueError("Patch hunk count mismatch")
            hunks += 1
        output.extend(original[cursor:])
        result = ("\n".join(output) + "\n" if output else "").encode()
        if not hunks or len(result) > MAX_FILE:
            raise ValueError("Empty or oversized patch result")
        if mode == "delete":
            if result or not original:
                raise ValueError("Deletion must remove the entire nonempty file")
            changed[path] = None
        elif mode == "create":
            if not result:
                raise ValueError("Creation requires nonempty text")
            changed[path] = result
        else:
            if result == originals[path]:
                raise ValueError("Unchanged patch result")
            changed[path] = result
    return changed


def snapshot(draft, expected, check):
    _canonical(draft, True)
    receipt = draft / "receipt.json"
    _canonical(receipt)
    raw = _read(draft, "receipt.json", 1024**2)
    if digest(raw) != expected:
        raise PermissionError("Source receipt digest mismatch")
    doc = json.loads(raw)
    if (not isinstance(doc, dict) or doc.get("name") != draft.name
            or doc.get("version") != 1 or doc.get("state") != "prepared"
            or doc.get("executable") is not False or not isinstance(doc.get("manifest"), list)):
        raise ValueError("Invalid prepared source receipt")
    source = draft / "source"
    _canonical(source, True)
    files, dirs, total = {}, [], 0
    def fail(error):
        raise error
    for directory, children, names in os.walk(source, followlinks=False, onerror=fail):
        for name in children + names:
            check()
            path = Path(directory) / name
            relative = safe_path(path.relative_to(source).as_posix())
            _canonical(path, name in children)
            if len(files) + len(dirs) >= 256:
                raise ValueError("Source tree exceeds capacity")
            if name in children:
                dirs.append(relative)
            else:
                value = _read(source, relative, MAX_FILE)
                total += len(value)
                if total > MAX_TOTAL:
                    raise ValueError("Source tree exceeds capacity")
                files[relative] = value
    manifest = [{"path": path, "bytes": len(value), "sha256": digest(value)}
                for path, value in sorted(files.items())]
    if doc["manifest"] != manifest or doc.get("files") != len(files) or doc.get("bytes") != total:
        raise PermissionError("Source files differ from reviewed receipt")
    return files, tuple(sorted(dirs))


def stage_patch(root, guardian, source_name, target_name, patch, expected_receipt, expected_patch, *, confirm):
    """Prepare a new draft; never mutate source or admit executable code."""
    if (not all(isinstance(n, str) and NAME.fullmatch(n) for n in (source_name, target_name))
            or source_name == target_name
            or not all(isinstance(s, str) and SHA.fullmatch(s) for s in (expected_receipt, expected_patch))
            or not isinstance(patch, bytes) or not 0 < len(patch) <= MAX_PATCH
            or digest(patch) != expected_patch):
        raise ValueError("Invalid patch identity")
    root = Path(root)
    imports = root / "source-imports"
    original = imports / source_name
    target = imports / target_name
    with managed_operation(root, guardian, approval_action=ACTION) as check, workspace_lock(imports):
        if os.path.lexists(target):
            raise FileExistsError("Source draft already exists")
        files, dirs = snapshot(original, expected_receipt, check)
        changes = apply_exact(patch, files, check)
        result = dict(files)
        created, deleted, modified = [], [], []
        for path, value in sorted(changes.items()):
            if value is None:
                deleted.append(path)
                del result[path]
            else:
                (modified if path in files else created).append(path)
                result[path] = value
        # No directory/file conversion or implicit deletion of a directory.
        # Check the complete resulting tree before asking for approval.
        directories = set(dirs)
        for path in result:
            parts = Path(path).parts
            if path in directories or any("/".join(parts[:i]) in result
                                          for i in range(1, len(parts))):
                raise ValueError("Patch file/directory collision")
        for path in created:
            parts = Path(path).parts
            if any("/".join(parts[:i]) in files for i in range(1, len(parts))):
                raise ValueError("Patch cannot convert a source file to a directory")
        total = sum(map(len, result.values()))
        if total > MAX_TOTAL:
            raise ValueError("Patched source exceeds capacity")
        directory_digest = digest(json.dumps(dirs, separators=(",", ":")).encode())
        scope = f"source-patch:{source_name}:{target_name}:{expected_receipt}:{expected_patch}:{directory_digest}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit patch confirmation required")
        check()
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        manager = root.parents[3]
        state = root.parents[1]
        _canonical(manager, True)
        with tempfile.TemporaryDirectory(prefix=".developer-patch-", dir=manager) as temporary:
            wrapper = Path(temporary) / "draft"
            wrapper.mkdir(mode=0o700)
            source = wrapper / "source"
            source.mkdir(mode=0o700)
            for relative in dirs:
                check()
                (source / relative).mkdir(mode=0o700, parents=True, exist_ok=True)
            for relative, value in sorted(result.items()):
                check()
                _write(source, relative, value)
            receipt = {"version": 1, "name": target_name, "state": "prepared", "executable": False,
                       "parent": source_name, "parent_receipt_sha256": expected_receipt,
                       "patch_sha256": expected_patch, "changed": sorted(changes),
                       "created": created, "deleted": deleted, "modified": modified,
                       "files": len(result), "bytes": total,
                       "manifest": [{"path": path, "bytes": len(value), "sha256": digest(value)}
                                    for path, value in sorted(result.items())]}
            _write(wrapper, "receipt.json", (json.dumps(receipt, sort_keys=True) + "\n").encode())
            _write(wrapper, "change.patch", patch)
            for directory, _, _ in os.walk(wrapper, topdown=False):
                check()
                _sync_directory(Path(directory))
            if snapshot(original, expected_receipt, check) != (files, dirs):
                raise PermissionError("Source draft changed during confirmation")
            inventory(state, prepared=(wrapper, target.relative_to(state).as_posix()))
            with guardian.authorized_publication(epoch, ("developer.execute",)):
                check()
                if os.path.lexists(target):
                    raise FileExistsError("Source draft already exists")
                os.rename(wrapper, target)
                _sync_directory(imports)
            check()
            return receipt
