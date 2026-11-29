from types import SimpleNamespace
import stat

import pytest

from nexus import selfdev_identity as identity

UID = 1200


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setattr(identity.os, "getresuid", lambda: (UID,) * 3)
    monkeypatch.setattr(identity.pwd, "getpwuid", lambda uid: SimpleNamespace(pw_uid=uid, pw_name="maintainer"))
    monkeypatch.setattr(identity.sys.stdin, "fileno", lambda: 0)
    monkeypatch.setattr(identity.sys.stdout, "fileno", lambda: 1)
    monkeypatch.setattr(identity.os, "isatty", lambda fd: True)
    metadata = {fd: SimpleNamespace(st_mode=stat.S_IFCHR | 0o600, st_uid=UID, st_rdev=8) for fd in (0, 1)}
    monkeypatch.setattr(identity.os, "fstat", lambda fd: metadata[fd])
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
