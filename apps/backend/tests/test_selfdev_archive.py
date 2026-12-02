from hashlib import sha256
import os
import stat

import pytest

from nexus.selfdev_archive import ACTION, read_snapshot, store_snapshot


class Guardian:
    allowed = True

    def require(self, action):
        assert action == ACTION
        if not self.allowed:
            raise PermissionError(action)


@pytest.fixture
def case(tmp_path):
    directory = tmp_path / "archive"
    directory.mkdir(mode=0o700)
    data = b"synthetic snapshot"
    return Guardian(), directory, data, sha256(data).hexdigest()


def test_roundtrip(case):
    guardian, directory, data, digest = case
    result = store_snapshot(*case)
    assert result == {"archive_id": digest, "bytes": len(data), "live_database_changed": False}
    assert read_snapshot(guardian, directory, digest) == data
    assert stat.S_IMODE((directory / (digest + ".sqlite")).stat().st_mode) == 0o600
    assert len(list(directory.iterdir())) == 1


def test_no_overwrite(case):
    store_snapshot(*case)
    with pytest.raises(FileExistsError):
        store_snapshot(*case)
    assert read_snapshot(case[0], case[1], case[3]) == case[2]
    assert len(list(case[1].iterdir())) == 1


def test_tampering(case):
    store_snapshot(*case)
    (case[1] / (case[3] + ".sqlite")).write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        read_snapshot(case[0], case[1], case[3])


def test_wrong_digest(case):
    with pytest.raises(ValueError, match="digest"):
        store_snapshot(*case[:3], "0" * 64)
    assert not list(case[1].iterdir())


@pytest.mark.parametrize("value", ["../review.db", "A" * 64, ""])
def test_invalid_id(case, value):
    with pytest.raises(ValueError):
        read_snapshot(case[0], case[1], value)


def test_unsafe_directory(case):
    case[1].chmod(0o755)
    with pytest.raises(PermissionError):
        store_snapshot(*case)


def test_symlink(case, tmp_path):
    target = tmp_path / "target"
    target.write_bytes(case[2])
    (case[1] / (case[3] + ".sqlite")).symlink_to(target)
    with pytest.raises(OSError):
        read_snapshot(case[0], case[1], case[3])
    with pytest.raises(FileExistsError):
        store_snapshot(*case)
    assert target.read_bytes() == case[2]


def test_hardlink(case, tmp_path):
    store_snapshot(*case)
    os.link(case[1] / (case[3] + ".sqlite"), tmp_path / "other")
    with pytest.raises(PermissionError):
        read_snapshot(case[0], case[1], case[3])


def test_guardian_denial(case):
    store_snapshot(*case)
    case[0].allowed = False
    with pytest.raises(PermissionError):
        read_snapshot(case[0], case[1], case[3])
    with pytest.raises(PermissionError):
        store_snapshot(*case)


def test_revocation_before_publish(case, monkeypatch):
    calls = iter([True, False])
    def require(action):
        if not next(calls):
            raise PermissionError(action)
    monkeypatch.setattr(case[0], "require", require)
    with pytest.raises(PermissionError):
        store_snapshot(*case)
    assert not list(case[1].iterdir())
