from pathlib import Path
from types import SimpleNamespace
import os
import stat

import pytest

from nexus.library_volumes import inspect_volume


@pytest.fixture
def volume(monkeypatch):
    device = Path("/dev/disk/by-uuid/ABCD-1234")
    mount = Path("/mnt/library")
    state = {"device": os.makedev(8, 17), "mounted": os.makedev(8, 17),
             "lines": "42 1 8:17 / /mnt/library rw - exfat /dev/sdb1 rw",
             "missing": False, "resolved": mount, "mode": stat.S_IFBLK}
    original_stat = Path.stat
    original_resolve = Path.resolve
    original_read = Path.read_text

    def fake_stat(self, *args, **kwargs):
        if self == device:
            if state["missing"]:
                raise FileNotFoundError()
            return SimpleNamespace(st_mode=state["mode"], st_rdev=state["device"])
        if self == mount:
            return SimpleNamespace(st_dev=state["mounted"])
        return original_stat(self, *args, **kwargs)

    def fake_resolve(self, *args, **kwargs):
        if self == mount:
            return state["resolved"]
        return original_resolve(self, *args, **kwargs)

    def fake_read(self, *args, **kwargs):
        if self == Path("/proc/self/mountinfo"):
            return state["lines"]
        return original_read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", fake_stat)
    monkeypatch.setattr(Path, "resolve", fake_resolve)
    monkeypatch.setattr(Path, "read_text", fake_read)
    return state


@pytest.mark.parametrize("filesystem", ["ext4", "exfat"])
def test_available(volume, filesystem):
    volume["lines"] = volume["lines"].replace("exfat", filesystem)
    assert inspect_volume("ABCD-1234", "/mnt/library")["status"] == "available"


def test_disconnected(volume):
    volume["missing"] = True
    assert inspect_volume("ABCD-1234", "/mnt/library")["status"] == "disconnected"


@pytest.mark.parametrize("change", [
    {"lines": ""},
    {"lines": "42 1 8:18 / /mnt/library rw - exfat /dev/sdc1 rw"},
    {"lines": "42 1 8:17 /subdir /mnt/library rw - exfat /dev/sdb1 rw"},
    {"lines": "42 1 8:17 / /mnt/library rw - tmpfs none rw"},
    {"lines": "invalid"},
    {"mounted": os.makedev(8, 18)},
    {"resolved": Path("/mnt/other")},
    {"mode": stat.S_IFREG},
])
def test_blocked(volume, change):
    volume.update(change)
    assert inspect_volume("ABCD-1234", "/mnt/library")["status"] == "blocked"


def test_ambiguous_mount(volume):
    volume["lines"] += "\n" + volume["lines"]
    assert inspect_volume("ABCD-1234", "/mnt/library")["status"] == "blocked"


@pytest.mark.parametrize("uuid,mount", [
    ("../bad", "/mnt/library"), ("", "/mnt/library"),
    ("ABCD-1234", "/"), ("ABCD-1234", "relative"),
    ("ABCD-1234", "/mnt/../library"),
])
def test_invalid_configuration(uuid, mount):
    assert inspect_volume(uuid, mount)["status"] == "blocked"


def test_root_device_rejected(volume):
    volume["device"] = os.stat("/").st_dev
    assert inspect_volume("ABCD-1234", "/mnt/library")["status"] == "blocked"
