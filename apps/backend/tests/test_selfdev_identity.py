from types import SimpleNamespace
import stat

import pytest

from nexus import selfdev_identity as identity

UID = 1200


@pytest.fixture
def session(monkeypatch):
    metadata = {fd: SimpleNamespace(st_mode=stat.S_IFCHR | 0o600, st_uid=UID, st_rdev=8) for fd in (0, 1)}
    # Isolate test doubles in the target module, not the shared standard-library
    # modules or pytest's captured streams. In particular pytest itself uses
    # os.fstat while suspending and resuming capture during fixture setup.
    monkeypatch.setattr(identity, "os", SimpleNamespace(
        getresuid=lambda: (UID,) * 3, isatty=lambda fd: True,
        fstat=lambda fd: metadata[fd]))
    monkeypatch.setattr(identity, "pwd", SimpleNamespace(
        getpwuid=lambda uid: SimpleNamespace(pw_uid=uid, pw_name="maintainer")))
    monkeypatch.setattr(identity, "sys", SimpleNamespace(
        stdin=SimpleNamespace(fileno=lambda: 0), stdout=SimpleNamespace(fileno=lambda: 1)))
    return metadata


def test_attribution(session):
    assert identity.maintenance_account(UID) == "maintainer"


@pytest.mark.parametrize("uid", [0, True, -1, 1201])
def test_wrong_uid(session, uid):
    with pytest.raises(PermissionError):
        identity.maintenance_account(uid)


def test_no_account(session, monkeypatch):
    def missing(uid):
        raise KeyError(uid)
    monkeypatch.setattr(identity.pwd, "getpwuid", missing)
    with pytest.raises(PermissionError):
        identity.maintenance_account(UID)


def test_no_tty(session, monkeypatch):
    monkeypatch.setattr(identity.os, "isatty", lambda fd: False)
    with pytest.raises(PermissionError):
        identity.maintenance_account(UID)


@pytest.mark.parametrize("attribute,value", [("st_uid", 1201), ("st_mode", stat.S_IFREG | 0o600),
                                                ("st_mode", stat.S_IFCHR | 0o620), ("st_rdev", 9)])
def test_wrong_terminal(session, attribute, value):
    setattr(session[1], attribute, value)
    with pytest.raises(PermissionError):
        identity.maintenance_account(UID)


def test_fixture_preserves_standard_library_capture(session, tmp_path):
    import os
    import pwd
    import sys

    assert identity.os is not os and identity.pwd is not pwd and identity.sys is not sys
    path = tmp_path / "capture.txt"
    path.write_bytes(b"capture")
    with path.open("rb") as stream:
        assert os.fstat(stream.fileno()).st_size == 7
    assert identity.maintenance_account(UID) == "maintainer"
