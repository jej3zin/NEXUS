import pytest
from nexus.guardian import RuntimeGuardian, Policy

def test_approval(tmp_path):
    g = RuntimeGuardian(tmp_path/"db", Policy(allowed=frozenset({"guardian.stop","guardian.resume"}), approval_required=frozenset({"files.write"})))
    token = g.approve("files.write","exact-target")
    g.require("files.write",scope="exact-target",approval=token)
    with pytest.raises(PermissionError):
        g.require("files.write",scope="exact-target",approval=token)
    token = g.approve("files.write","exact-target")
    with pytest.raises(PermissionError):
        g.require("files.write",scope="different",approval=token)
    token = g.approve("files.write","exact-target")
    g.set_stopped(True)
    g.set_stopped(False)
    with pytest.raises(PermissionError):
        g.require("files.write",scope="exact-target",approval=token)


def test_grants_are_consumer_bound_and_expire_by_operation(tmp_path, monkeypatch):
    import nexus.guardian as module
    g = RuntimeGuardian(tmp_path/"db", Policy(approval_required=frozenset({"files.write", "network.external"})))
    clock = [100.]
    monkeypatch.setattr(module, "monotonic", lambda: clock[0])
    token = g.approve("network.external", "resource", consumer="research.document", ttl=3)
    with pytest.raises(PermissionError):
        g.require("network.external", scope="resource", approval=token, consumer="integration.github")
    with pytest.raises(PermissionError):
        g.require("network.external", scope="resource", approval=token, consumer="research.document")
    token = g.approve("files.write", "resource")
    clock[0] += 15
    with pytest.raises(PermissionError):
        g.require("files.write", scope="resource", approval=token)
    with pytest.raises(ValueError):
        g.approve("files.write", "resource", ttl=16)
    assert "resource" not in str(g.audit())
