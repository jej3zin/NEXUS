import os
from types import SimpleNamespace

import pytest

from nexus import selfdev_disk_budget as disk


def stats(**changes):
    return SimpleNamespace(**dict(dict(f_flag=0, f_frsize=4096, f_bavail=262144,
                                       f_files=100000, f_favail=4096), **changes))


def test_real_filesystem_probe(tmp_path, monkeypatch):
    monkeypatch.setattr(disk, 'MIN_FREE_BYTES', 1)
    monkeypatch.setattr(disk, 'MIN_FREE_INODES', 1)
    disk.require_disk_space((tmp_path,))


@pytest.mark.parametrize('change', [dict(f_bavail=262143), dict(f_favail=4095),
    dict(f_frsize=0), dict(f_files=0), dict(f_flag=os.ST_RDONLY)])
def test_low_or_unknown_capacity_denied(tmp_path, monkeypatch, change):
    monkeypatch.setattr(disk.os, 'fstatvfs', lambda fd: stats(**change))
    with pytest.raises(PermissionError):
        disk.DiskGuard((tmp_path,))


def test_each_directory_checked(tmp_path, monkeypatch):
    other = tmp_path/'other'
    other.mkdir()
    seen = []
    def probe(fd):
        seen.append(os.readlink(f'/proc/self/fd/{fd}'))
        return stats(f_bavail=0) if seen[-1] == str(other) else stats()
    monkeypatch.setattr(disk.os, 'fstatvfs', probe)
    with pytest.raises(PermissionError):
        disk.require_disk_space((tmp_path, other))
    assert seen == [str(tmp_path), str(other)]


def test_symlink_and_missing_paths_denied(tmp_path):
    link = tmp_path/'link'
    link.symlink_to(tmp_path, target_is_directory=True)
    for path in (link, tmp_path/'missing'):
        with pytest.raises(PermissionError):
            disk.require_disk_space((path,))


def test_probe_failure_denies_and_closes_fd(tmp_path, monkeypatch):
    seen = []
    def probe(fd):
        seen.append(fd)
        raise OSError('unavailable')
    monkeypatch.setattr(disk.os, 'fstatvfs', probe)
    with pytest.raises(PermissionError):
        disk.require_disk_space((tmp_path,))
    with pytest.raises(OSError):
        os.fstat(seen[0])


def test_poll_is_bounded_and_denial_latched(tmp_path, monkeypatch):
    now, calls, available = [0.0], [], [True]
    monkeypatch.setattr(disk, 'monotonic', lambda: now[0])
    def probe(fd):
        calls.append(fd)
        return stats() if available[0] else stats(f_bavail=0)
    monkeypatch.setattr(disk.os, 'fstatvfs', probe)
    guard = disk.DiskGuard((tmp_path,))
    assert not guard.cancelled() and len(calls)==1
    available[0] = False
    now[0] += disk.POLL_SECONDS
    assert guard.cancelled() and len(calls)==2
    available[0] = True
    assert guard.cancelled() and len(calls)==2
    with pytest.raises(PermissionError): guard.require()
    assert not disk.DiskGuard((tmp_path,)).cancelled()


def test_explicit_recheck_before_poll_deadline(tmp_path, monkeypatch):
    available = [True]
    monkeypatch.setattr(disk.os, 'fstatvfs', lambda fd: stats() if available[0] else stats(f_bavail=0))
    guard = disk.DiskGuard((tmp_path,))
    available[0] = False
    with pytest.raises(PermissionError): guard.require()
    assert guard.cancelled()


@pytest.mark.parametrize('paths', [(), ('/tmp',)*17])
def test_path_count_limit(paths):
    with pytest.raises(ValueError): disk.require_disk_space(paths)
