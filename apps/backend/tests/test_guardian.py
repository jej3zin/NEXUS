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
