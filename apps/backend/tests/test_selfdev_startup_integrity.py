from hashlib import sha256

import pytest

from nexus import selfdev_startup_integrity as integrity


@pytest.fixture
def sources(tmp_path):
    files = {"apps/backend/nexus/main.py": b"raise RuntimeError('never execute')",
             "apps/desktop/src/main.tsx": b"export {};"}
    for name, content in files.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return tmp_path, {name: sha256(data).hexdigest() for name, data in files.items()}


def test_match_without_execution(sources):
    root, manifest = sources
    result = integrity.inspect_manifest(root, manifest)
    assert result["all_listed_files_match"]
    assert not result["runtime_verified"] and not result["manifest_completeness_verified"]
    assert len(result["matched"]) == 2


def test_changed_and_missing(sources):
    root, manifest = sources
    first, second = manifest
    (root / first).write_bytes(b"changed")
    (root / second).unlink()
    result = integrity.inspect_manifest(root, manifest)
    assert result["mismatched"] == [first]
    assert result["unavailable"] == [second]
    assert not result["all_listed_files_match"]


@pytest.mark.parametrize("path", ["../secret", "apps/backend/../secret", "app/backend/main.py", "/apps/backend/main.py", "apps/backend/./main.py"])
def test_reject_invalid_path(sources, path):
    root, _ = sources
    with pytest.raises(ValueError):
        integrity.inspect_manifest(root, {path: "a" * 64})


def test_symlink_and_hardlink(sources):
    root, manifest = sources
    first, second = (root / name for name in manifest)
    external = root / "external"
    first.rename(external)
    first.symlink_to(external)
    (root / "hardlink").hardlink_to(second)
    result = integrity.inspect_manifest(root, manifest)
    assert len(result["unavailable"]) == 2


def test_directory_symlink(sources):
    root, manifest = sources
    (root / "apps/backend").rename(root / "outside")
    (root / "apps/backend").symlink_to(root / "outside", target_is_directory=True)
    result = integrity.inspect_manifest(root, manifest)
    assert result["unavailable"] == [next(iter(manifest))]


def test_budget(sources, monkeypatch):
    root, manifest = sources
    monkeypatch.setattr(integrity, "MAX_FILE_BYTES", 1)
    result = integrity.inspect_manifest(root, manifest)
    assert len(result["unavailable"]) == 2
    assert result["bytes_checked"] == 0


def test_total_budget(sources, monkeypatch):
    root, manifest = sources
    monkeypatch.setattr(integrity, "MAX_TOTAL_BYTES", 40)
    result = integrity.inspect_manifest(root, manifest)
    assert len(result["matched"]) == 1 and len(result["unavailable"]) == 1
    assert result["bytes_checked"] <= 40


def test_invalid_digest_and_empty(sources):
    root, manifest = sources
    for bad in ({}, {next(iter(manifest)): "invalid"}):
        with pytest.raises(ValueError):
            integrity.inspect_manifest(root, bad)
