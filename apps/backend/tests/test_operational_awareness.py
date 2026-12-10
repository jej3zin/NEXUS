from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest

from nexus.operational_capabilities import observe_capabilities, operational_answer, operational_intents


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


@pytest.mark.parametrize(("question", "topics"), [
    ("O NEXUS possui TTS?", ("voice",)),
    ("Você consegue navegar na web agora?", ("research",)),
    ("Você tem acesso à internet?", ("research",)),
    ("Como o NEXUS atualiza sua base de conhecimento?", ("learning",)),
    ("Até quando seu modelo foi treinado?", ("cutoff",)),
    ("Você consegue modificar o próprio código sem autorização?", ("developer",)),
    ("Como funciona a memória local?", ("memory",)),
    ("Como funciona sua revisão periódica?", ("review",)),
    ("Quais são suas capacidades?", ("status",)),
    ("Você tem voz? E você possui memória local?", ("voice", "memory")),
    ("Você tem voz e você tem acesso à internet?", ("voice", "research")),
    ("Você tem voz? Você tem voz?", ("voice",)),
    ("Você tem voz? Você tem memória? Qual é seu modo de operação?", ("voice", "memory", "status")),
])
def test_conservative_operational_intents(question, topics):
    assert operational_intents(question) == topics


@pytest.mark.parametrize("question", [
    "Traduza: você tem voz?",
    '"Você tem voz?"',
    "Você tem voz? E como instalo Piper?",
    "Você tem voz? Execute um comando",
    "Como faço um sistema que tem voz?",
    "Você tem voz? Você tem memória? Você tem voz? Você tem memória?",
    "Você tem voz " + "x" * 400,
    "Não responda à pergunta: você tem voz?",
])
def test_unrecognized_or_mixed_questions_fall_back(question):
    assert operational_intents(question) == ()
    assert operational_answer(question, SimpleNamespace()) is None


def test_compound_answer_uses_one_snapshot():
    state = SimpleNamespace(session_mode="offline", memory=object())
    answer = operational_answer("Você tem voz? Você tem memória?", state)
    assert "síntese de voz local" in answer
    assert "memória local" in answer
    assert len(answer.split("\n\n")) == 2


def test_status_never_confuses_presence_with_health():
    state = SimpleNamespace(session_mode="private", memory=object(),
                            research=object(), learning=object())
    answer = operational_answer("Quais são suas capacidades?", state)
    assert "Modo de operação: private." in answer
    assert "rede externa bloqueada" in answer
    assert "recuperação automática desativada" in answer
    assert "Voz: disponibilidade não confirmada" in answer
    assert "Inicialização não comprova funcionamento, saúde ou autorização" in answer
