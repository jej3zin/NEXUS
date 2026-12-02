"""Read-only archive retention report. Never removes or changes a backup."""
import os
import re
import stat

from nexus.selfdev_archive import MAX_BYTES, _directory

ACTION = "selfdev.backup.catalog"
MAX_ENTRIES = 4096
_NAME = re.compile(r"([0-9a-f]{64})\.sqlite")


def retention_report(guardian, directory, *, keep_latest=5):
    """Return metadata-based candidates for human review, not deletion permission.

    Modification times are not authenticated creation dates. Integrity and
    recoverability of each archive must be checked separately.
    """
    guardian.require(ACTION)
    if type(keep_latest) is not int or not 1 <= keep_latest <= MAX_ENTRIES:
        raise ValueError("Invalid retention count")
    archives = []
    skipped = 0
    with _directory(directory) as fd, os.scandir(fd) as entries:
        for index, entry in enumerate(entries, 1):
            if index > MAX_ENTRIES:
                raise ValueError("Archive catalog limit exceeded")
            match = _NAME.fullmatch(entry.name)
            if match is None:
                skipped += 1
                continue
            info = entry.stat(follow_symlinks=False)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1
                    or not 0 < info.st_size <= MAX_BYTES):
                raise PermissionError("Unsafe archive entry; review directory manually")
            archives.append({"archive_id": match[1], "bytes": info.st_size,
                             "modified_ns": info.st_mtime_ns})
    guardian.require(ACTION)
    archives.sort(key=lambda item: (-item["modified_ns"], item["archive_id"]))
    for index, item in enumerate(archives):
        # Preserve equal timestamps at the retention boundary.
        keep = index < keep_latest or item["modified_ns"] == archives[keep_latest - 1]["modified_ns"]
        item["recommendation"] = "keep" if keep else "review_manually"
    return {"archives": archives, "total_bytes": sum(item["bytes"] for item in archives),
            "skipped_entries": skipped, "keep_latest": keep_latest,
            "integrity_verified": False, "deletion_authorized": False}
