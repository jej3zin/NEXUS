import os
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from nexus import library_volume_handle as handles


@pytest.fixture
def simulated_device(tmp_path, monkeypatch):
    root = tmp_path / "library"
    root.mkdir()
    device = Path("/dev/disk/by-uuid/ABCD-1234")
    actual_stat = Path.stat
    state = {"status": "available", "device": root.stat().st_dev}
    def fake_stat(self, *args, **kwargs):
        if self == device:
            return SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=state["device"])
        return actual_stat(self, *args, **kwargs)
    monkeypatch.setattr(Path, "stat", fake_stat)
    monkeypatch.setattr(handles, "inspect_volume",
                        lambda *args: {"status": state["status"]})
    return root, state


def test_handle_closes(simulated_device):
    root, _ = simulated_device
    with handles.pin_volume("ABCD-1234", str(root)) as fd:
        assert os.fstat(fd).st_ino == root.stat().st_ino
        assert not os.get_inheritable(fd)
    with pytest.raises(OSError):
        os.fstat(fd)


def test_handle_closes_on_exception(simulated_device):
    root, _ = simulated_device
    with pytest.raises(ValueError):
        with handles.pin_volume("ABCD-1234", str(root)) as fd:
            raise ValueError("caller failure")
    with pytest.raises(OSError):
        os.fstat(fd)


def test_wrong_device(simulated_device):
    root, state = simulated_device
    state["device"] += 1
    with pytest.raises(RuntimeError):
        with handles.pin_volume("ABCD-1234", str(root)):
            pytest.fail("unexpected handle")


def test_unavailable(simulated_device):
    root, state = simulated_device
    state["status"] = "disconnected"
    with pytest.raises(RuntimeError):
        with handles.pin_volume("ABCD-1234", str(root)):
            pytest.fail("unexpected handle")


def test_symlink_final(simulated_device):
    root, _ = simulated_device
    link = root.parent / "link"
    link.symlink_to(root, target_is_directory=True)
    with pytest.raises(OSError):
        with handles.pin_volume("ABCD-1234", str(link)):
            pytest.fail("unexpected handle")


def test_symlink_parent(simulated_device):
    root, _ = simulated_device
    child = root / "child"
    child.mkdir()
    link = root.parent / "link"
    link.symlink_to(root, target_is_directory=True)
    with pytest.raises(OSError):
        with handles.pin_volume("ABCD-1234", str(link / "child")):
            pytest.fail("unexpected handle")


def test_identity_revoked(simulated_device, monkeypatch):
    root, _ = simulated_device
    statuses = iter(["available", "blocked"])
    monkeypatch.setattr(handles, "inspect_volume",
                        lambda *args: {"status": next(statuses)})
    with pytest.raises(RuntimeError):
        with handles.pin_volume("ABCD-1234", str(root)):
            pytest.fail("unexpected handle")
