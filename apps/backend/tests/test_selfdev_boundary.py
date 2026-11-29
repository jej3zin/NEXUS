from pathlib import Path
import stat
from types import SimpleNamespace

import pytest

from nexus import selfdev_boundary as boundary

ROOT = Path("/var/lib/maintenance")
UID = 1200
AGENT = 1300


@pytest.fixture
def metadata(monkeypatch):
    def info(mode, owner=UID, links=1):
        return SimpleNamespace(st_mode=mode, st_uid=owner, st_nlink=links)
    records = {p: info(stat.S_IFDIR | 0o755, 0) for p in ROOT.parents}
    records[ROOT] = info(stat.S_IFDIR | 0o700)
    for name in ("review.db", "guardian.db"):
        records[ROOT / name] = info(stat.S_IFREG | 0o600)

    def lstat(path):
        if path not in records:
            raise FileNotFoundError(path)
        return records[path]

    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(boundary.os, "getresuid", lambda: (UID,) * 3)
    return records


def check(**kwargs):
    return boundary.check_maintenance_boundary(**(
        {"maintenance_uid": UID, "agent_uid": AGENT, "storage": ROOT} | kwargs
    ))


def test_private_storage(metadata):
    result = check()
    assert result["identity_and_storage_checked"]
    assert not result["sandbox_verified"]
    assert not result["human_authenticated"]


@pytest.mark.parametrize("value", [0, -1, True, "1200"])
def test_invalid_uid(metadata, value):
    with pytest.raises(ValueError):
        check(maintenance_uid=value)


def test_same_identity(metadata):
    with pytest.raises(PermissionError):
        check(agent_uid=UID)


def test_saved_uid_mismatch(metadata, monkeypatch):
    monkeypatch.setattr(boundary.os, "getresuid", lambda: (UID, UID, 0))
    with pytest.raises(PermissionError):
        check()


@pytest.mark.parametrize("path", ["relative", "/", "/var/../lib", "//var/lib"])
def test_invalid_root(metadata, path):
    with pytest.raises(ValueError):
        check(storage=path)


@pytest.mark.parametrize("path,mode,owner,links", [
    (ROOT, stat.S_IFLNK | 0o777, UID, 1),
    (ROOT, stat.S_IFDIR | 0o750, UID, 1),
    (ROOT, stat.S_IFDIR | 0o700, AGENT, 1),
    (ROOT.parent, stat.S_IFDIR | 0o777, 0, 1),
    (ROOT / "review.db", stat.S_IFREG | 0o644, UID, 1),
    (ROOT / "review.db", stat.S_IFREG | 0o600, UID, 2),
    (ROOT / "guardian.db", stat.S_IFLNK | 0o777, UID, 1),
    (ROOT / "review.db-wal", stat.S_IFREG | 0o600, AGENT, 1),
])
def test_unsafe_metadata(metadata, path, mode, owner, links):
    metadata[path] = SimpleNamespace(st_mode=mode, st_uid=owner, st_nlink=links)
    with pytest.raises(PermissionError):
        check()


def test_database_must_exist(metadata):
    del metadata[ROOT / "review.db"]
    with pytest.raises(FileNotFoundError):
        check()
