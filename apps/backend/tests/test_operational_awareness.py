from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest

from nexus.operational_capabilities import observe_capabilities, operational_answer


def test_unknown_components_are_not_assumed_available():
    snapshot = observe_capabilities(SimpleNamespace())
    assert snapshot.session_mode == "unknown"
    assert all(item.presence == "unconfirmed" for item in snapshot.capabilities)
    assert snapshot.get("research").session_constraint == "unconfirmed"
    with pytest.raises(KeyError):
        snapshot.get("unknown")
    with pytest.raises(FrozenInstanceError):
        snapshot.session_mode = "offline"


@pytest.mark.parametrize("mode", ["offline", "private", "balanced", "economy",
                                  "performance", "development"])
def test_capability_snapshot_distinguishes_presence_and_mode(mode):
    state = SimpleNamespace(session_mode=mode, memory=object(), learning=object(),
                            research=object(), knowledge_scheduler=object(), agents=object())
    snapshot = observe_capabilities(state)
    assert snapshot.session_mode == mode
    assert snapshot.get("research").presence == "initialized"
    assert snapshot.get("voice").presence == "unconfirmed"
    assert snapshot.get("training_cutoff").presence == "unconfirmed"
    assert snapshot.get("research").session_constraint == (
        "external_network_blocked" if mode in ("offline", "private") else "conditional")
    assert snapshot.get("review").session_constraint == (
        "scheduled_review_disabled" if mode == "private" else "conditional")
    assert snapshot.get("learning").session_constraint == (
        "automatic_retrieval_disabled" if mode == "private" else "conditional")
    assert snapshot.get("developer").session_constraint == "conditional"


def test_observations_are_fresh_not_cached():
    state = SimpleNamespace(session_mode="balanced", learning=object())
    before = observe_capabilities(state)
    state.session_mode = "private"
    state.learning = None
    after = observe_capabilities(state)
    assert before.get("learning").presence == "initialized"
    assert after.get("learning").presence == "unconfirmed"
    assert after.get("learning").session_constraint == "automatic_retrieval_disabled"
    assert "não foi confirmada" in operational_answer(
        "Como você atualiza seus conhecimentos?", state)


def test_snapshot_never_invokes_components():
    class Component:
        def __getattr__(self, name):
            raise AssertionError("Capability observation must not probe components")

    state = SimpleNamespace(session_mode="offline", learning=Component(),
                            research=Component(), core=Component())
    assert observe_capabilities(state).get("learning").presence == "initialized"
    assert "rede externa está bloqueada" in operational_answer(
        "Como você atualiza seus conhecimentos?", state)
