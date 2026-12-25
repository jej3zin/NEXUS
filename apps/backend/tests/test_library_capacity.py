from types import SimpleNamespace
from contextlib import nullcontext
from nexus import library_volume_handle as handles
import os

import pytest

from nexus import library_volumes


@pytest.fixture
def capacity(monkeypatch):
    state = {"status": "available", "f_frsize": 4096, "f_bavail": 100,
             "f_blocks": 200, "f_flag": 0}
    monkeypatch.setattr(library_volumes, "inspect_volume",
                        lambda uuid, mountpoint: {"status": state["status"]})
    monkeypatch.setattr(handles, "pin_volume", lambda *args: nullcontext(42))
    monkeypatch.setattr(handles, "mount_id_matches", lambda *args: True)
    monkeypatch.setattr(os, "fstatvfs", lambda fd: SimpleNamespace(**state))
    return state


def probe(reserve=4096, requested=4096):
    return library_volumes.inspect_capacity("ABCD-1234", "/mnt/library",
                                            reserve_bytes=reserve,
                                            requested_bytes=requested)


def test_capacity_available(capacity):
    result = probe()
    assert result["status"] == "available"
    assert result["available_bytes"] == 409600
    assert result["total_bytes"] == 819200


def test_exact_boundary(capacity):
    assert probe(4096, 405504)["status"] == "available"


def test_insufficient(capacity):
    assert probe(4096, 405505)["reason"] == "insufficient_space"


def test_readonly(capacity):
    capacity["f_flag"] = os.ST_RDONLY
    assert probe()["reason"] == "read_only"


@pytest.mark.parametrize("reserve,requested", [(-1, 0), (0, -1), (True, 0), (0, 1.5)])
def test_invalid_request(capacity, reserve, requested):
    assert probe(reserve, requested)["reason"] == "invalid_capacity_request"


@pytest.mark.parametrize("change", [{"f_frsize": 0}, {"f_bavail": -1}, {"f_bavail": 201}])
def test_invalid_stats(capacity, change):
    capacity.update(change)
    assert probe()["reason"] == "invalid_capacity"


def test_disconnected(capacity):
    capacity["status"] = "disconnected"
    assert probe()["status"] == "disconnected"


def test_identity_changed(capacity, monkeypatch):
    statuses = iter(["available", "blocked"])
    monkeypatch.setattr(library_volumes, "inspect_volume",
                        lambda *args: {"status": next(statuses)})
    assert probe()["reason"] == "identity_changed"


def test_stat_failure(capacity, monkeypatch):
    def fail(path):
        raise OSError("unavailable")
    monkeypatch.setattr(os, "fstatvfs", fail)
    assert probe()["reason"] == "capacity_unavailable"


def test_mount_changed(capacity, monkeypatch):
    monkeypatch.setattr(handles, "mount_id_matches", lambda *args: False)
    assert probe()["reason"] == "identity_changed"
