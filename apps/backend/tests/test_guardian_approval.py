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


def test_revoked_authorization_corrects_its_audit_event(tmp_path, monkeypatch):
    from nexus.guardian import RuntimeGuardian, Policy
    from threading import Thread
    import pytest

    guardian = RuntimeGuardian(tmp_path / "guardian.db", Policy(
        allowed=frozenset({"memory.read", "guardian.stop"})))
    audit = guardian._audit

    def stop_after_insert(db, action, decision):
        event = audit(db, action, decision)
        if action == "memory.read":
            thread = Thread(target=lambda: guardian.set_stopped(True))
            thread.start()
            thread.join(timeout=2)
            assert not thread.is_alive(), "stop must remain independent of the audit lock"
        return event

    monkeypatch.setattr(guardian, "_audit", stop_after_insert)
    with pytest.raises(PermissionError):
        guardian.require("memory.read")
    events = guardian.audit(action="memory.read")
    assert len(events) == 1
    assert events[0]["decision"] == "deny"
    assert guardian.status()["stopped"]
