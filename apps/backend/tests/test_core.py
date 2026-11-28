import pytest
from nexus.core import Core

def test_event_delivery():
    core = Core()
    received = []
    core.events.subscribe("ready", received.append)
    core.events.publish("ready", {"version": 1})
    assert received == [{"version": 1}]

def test_guardian_denies_unknown_actions():
    core = Core()
    core.guardian.require("health.read")
    with pytest.raises(PermissionError):
        core.guardian.require("shell.execute")
