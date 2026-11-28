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
