import pytest
from nexus.guardian import Policy, Decision

def test_default_deny():
    policy = Policy()
    assert policy.evaluate("unknown") == Decision.DENY
    with pytest.raises(PermissionError):
        policy.require("unknown")

def test_approval_precedes_allow():
    policy = Policy(frozenset({"read", "delete"}), frozenset({"delete"}))
    policy.require("read")
    assert policy.evaluate("delete") == Decision.APPROVAL_REQUIRED
    with pytest.raises(PermissionError):
        policy.require("delete")


@pytest.mark.parametrize("consumer", ["research.release", "research.discovery", "research.comparison"])
def test_research_consumer_scoped_single_use(tmp_path, consumer):
    from nexus.guardian import RuntimeGuardian
    db = tmp_path / "guardian.db"
    db.touch()
    guardian = RuntimeGuardian(db, Policy(
        allowed=frozenset({"guardian.stop", "guardian.resume"}),
        approval_required=frozenset({"network.external", "system.execute", "files.write"})))
    scope = "https://example.org/research"
    with pytest.raises(PermissionError):
        guardian.approve("system.execute", scope, consumer=consumer)
    with pytest.raises(PermissionError):
        guardian.approve("files.write", scope, consumer=consumer)
    with pytest.raises(ValueError):
        guardian.approve("network.external", scope, consumer="unknown")
    token = guardian.approve("network.external", scope, consumer=consumer)
    guardian.require("network.external", scope=scope, approval=token, consumer=consumer)
    with pytest.raises(PermissionError):
        guardian.require("network.external", scope=scope, approval=token, consumer=consumer)
    token = guardian.approve("network.external", scope, consumer=consumer)
    with pytest.raises(PermissionError):
        guardian.require("network.external", scope=scope+"/other", approval=token, consumer=consumer)
    token = guardian.approve("network.external", scope, consumer=consumer)
    with pytest.raises(PermissionError):
        guardian.require("network.external", scope=scope, approval=token, consumer="controller")
    token = guardian.approve("network.external", scope, consumer=consumer)
    guardian.set_stopped(True)
    guardian.set_stopped(False)
    with pytest.raises(PermissionError):
        guardian.require("network.external", scope=scope, approval=token, consumer=consumer)
