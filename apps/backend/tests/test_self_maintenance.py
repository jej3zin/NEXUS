"""Unit tests for Foundation self-maintenance core (no live profile required)."""

from pathlib import Path
import os
import time

import pytest

from nexus.self_maintenance import (
    ALLOWED_TREES,
    RETENTION_SECONDS,
    apply_cleanup,
    build_preview,
    scan_candidates,
)


@pytest.fixture
def foundation_root(tmp_path: Path):
    root = tmp_path / "nexus" / "foundation"
    root.mkdir(parents=True, mode=0o700)
    for name in ALLOWED_TREES:
        (root / name).mkdir()
    # Protected artefacts that must never be selected.
    (root / "nexus.db").write_bytes(b"active-db")
    (root / "api-token").write_text("0" * 64)
    (root / ("backup-20260101T000000Z-" + "a" * 32 + ".db")).write_bytes(b"backup")
    return root


def _old_file(path: Path, content: bytes = b"stale"):
    path.write_bytes(content)
    old = time.time() - (max(RETENTION_SECONDS.values()) + 3600)
    os.utime(path, (old, old))


def test_scan_ignores_protected_and_fresh(foundation_root: Path):
    _old_file(foundation_root / "logs" / "app.log", b"old-log")
    (foundation_root / "logs" / "fresh.log").write_bytes(b"fresh")
    _old_file(foundation_root / "cache" / "blob.bin", b"cache-data")
    candidates = scan_candidates(foundation_root)
    relatives = {c.relative for c in candidates}
    assert "logs/app.log" in relatives
    assert "cache/blob.bin" in relatives
    assert "logs/fresh.log" not in relatives
    assert not any(c.relative.startswith("nexus.db") for c in candidates)
    assert not any("backup-" in c.relative for c in candidates)
    assert not any(c.relative == "api-token" for c in candidates)


def test_preview_revision_stable(foundation_root: Path):
    _old_file(foundation_root / "tmp" / "partial.download", b"partial")
    a = build_preview(foundation_root, epoch=1, instance="test-instance")
    b = build_preview(foundation_root, epoch=1, instance="test-instance")
    assert a["revision"] == b["revision"]
    assert a["candidate_count"] == 1
    assert a["items"][0]["path"] == "tmp/partial.download"


def test_apply_requires_matching_revision(foundation_root: Path):
    _old_file(foundation_root / "logs" / "old.log", b"gone")
    preview = build_preview(foundation_root, epoch=2, instance="inst")
    fd = os.open(foundation_root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(ValueError, match="preview changed"):
            apply_cleanup(
                foundation_root,
                revision="0" * 64,
                epoch=2,
                instance="inst",
                directory_fd=fd,
                cancelled=lambda: False,
            )
        result = apply_cleanup(
            foundation_root,
            revision=preview["revision"],
            epoch=2,
            instance="inst",
            directory_fd=fd,
            cancelled=lambda: False,
        )
    finally:
        os.close(fd)
    assert result["removed_count"] == 1
    assert not (foundation_root / "logs" / "old.log").exists()
    assert (foundation_root / "nexus.db").exists()


def test_refuse_symlink(foundation_root: Path):
    target = foundation_root / "logs" / "real.log"
    _old_file(target, b"real")
    link = foundation_root / "logs" / "link.log"
    link.symlink_to(target)
    # Force old mtime on the symlink path itself is irrelevant; scanner must skip.
    candidates = scan_candidates(foundation_root)
    assert all(c.relative != "logs/link.log" for c in candidates)
