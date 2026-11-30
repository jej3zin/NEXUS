import os
from hashlib import sha256

import pytest

from nexus import selfdev_retention as retention
from nexus.selfdev_archive import ACTION as ARCHIVE, store_snapshot


class Guardian:
    allowed = True

    def require(self, action):
        assert action in {ARCHIVE, retention.ACTION}
        if not self.allowed:
            raise PermissionError(action)


@pytest.fixture
def case(tmp_path):
    directory = tmp_path / "backups"
    directory.mkdir(mode=0o700)
    return Guardian(), directory


def add(case, data, timestamp):
    guardian, directory = case
    digest = sha256(data).hexdigest()
    store_snapshot(guardian, directory, data, digest)
    os.utime(directory / (digest + ".sqlite"), ns=(timestamp, timestamp))
    return digest


def test_report_keeps_recent_and_ties_without_deleting(case):
    ids = [add(case, bytes([i]), t) for i, t in enumerate([1, 2, 2, 3])]
    before = sorted(p.name for p in case[1].iterdir())
    result = retention.retention_report(*case, keep_latest=2)
    assert result["total_bytes"] == 4
    assert {a["archive_id"] for a in result["archives"] if a["recommendation"] == "keep"} == set(ids[1:])
    assert result["archives"][-1]["recommendation"] == "review_manually"
    assert not result["integrity_verified"] and not result["deletion_authorized"]
    assert sorted(p.name for p in case[1].iterdir()) == before


def test_empty_and_unknown_files(case):
    (case[1] / ".pending-ignored").touch()
    result = retention.retention_report(*case)
    assert result["archives"] == [] and result["skipped_entries"] == 1


def test_fewer_than_minimum(case):
    add(case, b"one", 1)
    assert retention.retention_report(*case)["archives"][0]["recommendation"] == "keep"


@pytest.mark.parametrize("count", [0, True, -1, 4097, "5"])
def test_invalid_count(case, count):
    with pytest.raises(ValueError, match="count"):
        retention.retention_report(*case, keep_latest=count)


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "public", "empty"])
def test_unsafe_entry(case, kind, tmp_path):
    digest = add(case, b"data", 1)
    path = case[1] / (digest + ".sqlite")
    if kind == "symlink":
        path.unlink()
        path.symlink_to(tmp_path / "missing")
    elif kind == "hardlink":
        os.link(path, tmp_path / "link")
    elif kind == "public":
        path.chmod(0o644)
    else:
        path.write_bytes(b"")
    with pytest.raises(PermissionError, match="Unsafe archive"):
        retention.retention_report(*case)


def test_limit_includes_unknown_entries(case, monkeypatch):
    monkeypatch.setattr(retention, "MAX_ENTRIES", 2)
    for i in range(3):
        (case[1] / str(i)).touch()
    with pytest.raises(ValueError, match="catalog limit"):
        retention.retention_report(*case, keep_latest=1)


def test_guardian_denial(case):
    case[0].allowed = False
    with pytest.raises(PermissionError):
        retention.retention_report(*case)


def test_guardian_revocation(case, monkeypatch):
    calls = iter([True, False])
    def require(action):
        if not next(calls):
            raise PermissionError(action)
    monkeypatch.setattr(case[0], "require", require)
    with pytest.raises(PermissionError):
        retention.retention_report(*case)
