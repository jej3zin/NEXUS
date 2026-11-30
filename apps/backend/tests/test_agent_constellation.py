import pytest
from nexus.agent_controls import AgentControls, CATALOG
from nexus.schema import initialize_schema


def test_bulk_optional_availability_is_atomic_and_persistent(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    controls = AgentControls(path)
    assert all(controls.enabled(agent) for agents in CATALOG.values() for agent in agents)
    prior = controls.ticket("planner")
    controls.set("all_optional", "optional", False)
    restored = AgentControls(path)
    assert all(not restored.enabled(agent) for agents in CATALOG.values() for agent in agents)
    with pytest.raises(PermissionError):
        restored.ticket("planner")
    restored.set("all_optional", "optional", True)
    assert restored.ticket("planner") != prior
    assert all(restored.enabled(agent) for agents in CATALOG.values() for agent in agents)
    for name in ("guardian", "audit", "core"):
        with pytest.raises(ValueError):
            restored.set("agent", name, False)
        with pytest.raises(ValueError):
            restored.set("all_optional", name, False)
