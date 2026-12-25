import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_volume_guardian as library


def make_guardian(tmp_path, allowed=True):
    actions = {"guardian.stop", "guardian.resume"}
    if allowed:
        actions.add(library.ACTION)
    return RuntimeGuardian(tmp_path / "guardian.sqlite",
                           Policy(allowed=frozenset(actions)))


def inspect(guardian):
    return library.guarded_inspection(guardian, "ABCD", "/mnt/library",
                                      reserve_bytes=4096)


def test_allowed(tmp_path, monkeypatch):
    guardian = make_guardian(tmp_path)
    monkeypatch.setattr(library, "inspect_capacity",
                        lambda *a, **kw: {"status": "available"})
    assert inspect(guardian)["status"] == "available"
    assert any(row["action"] == library.ACTION and row["decision"] == "allow"
               for row in guardian.audit())


@pytest.mark.parametrize("stopped", [False, True])
def test_denied_before_probe(tmp_path, monkeypatch, stopped):
    guardian = make_guardian(tmp_path, allowed=stopped)
    if stopped:
        guardian.set_stopped(True)
    def forbidden(*a, **kw):
        pytest.fail("Unauthorized probe")
    monkeypatch.setattr(library, "inspect_capacity", forbidden)
    with pytest.raises(PermissionError):
        inspect(guardian)


@pytest.mark.parametrize("resume", [False, True])
def test_revoked_during_probe(tmp_path, monkeypatch, resume):
    guardian = make_guardian(tmp_path)
    def probe(*a, **kw):
        guardian.set_stopped(True)
        if resume:
            guardian.set_stopped(False)
        return {"status": "available"}
    monkeypatch.setattr(library, "inspect_capacity", probe)
    with pytest.raises(PermissionError):
        inspect(guardian)


def test_revoked_after_authorization(tmp_path, monkeypatch):
    guardian = make_guardian(tmp_path)
    require = guardian.require
    def revoke(action):
        require(action)
        guardian.set_stopped(True)
        guardian.set_stopped(False)
    monkeypatch.setattr(guardian, "require", revoke)
    def forbidden(*a, **kw):
        pytest.fail("Revoked inspection")
    monkeypatch.setattr(library, "inspect_capacity", forbidden)
    with pytest.raises(PermissionError):
        inspect(guardian)
