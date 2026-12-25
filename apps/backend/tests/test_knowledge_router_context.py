import asyncio
import json

import pytest
from nexus import knowledge_router_context as k
from test_knowledge_consultation import Store, Guardian, row


class LiveGuardian(Guardian):
    def __init__(self):
        super().__init__()
        self.policy = self
        self.stopped = False

    def status(self):
        return {"stopped": self.stopped}

    def evaluate(self, action):
        return "deny" if action in self.denied else "allow"


@pytest.mark.parametrize("task,mode", [("coding","offline"), ("planning","offline"),
    ("chat","private"), ("chat",None)])
def test_scope_denial(task, mode):
    with pytest.raises(PermissionError):
        k.require_scope(task, mode)


def test_scope_allowed():
    k.require_scope("chat", "offline")
    k.require_scope("reasoning", "balanced")


def test_context_preserves_prompt_and_provenance():
    prompt = 'Pergunta com "aspas" e acentos'
    enriched, info = k.prepare(Store([row()]), LiveGuardian(), 0, prompt, 4096, 512)
    payload = json.loads(enriched.split("following JSON:\n", 1)[1])
    assert payload["user_message"] == prompt
    assert payload["knowledge_excerpts"][0]["reported_metadata"]["source_claims_verified"] is False
    assert "untrusted reference data" in enriched
    assert info == {"status":"matched", "references":1}


@pytest.mark.parametrize("store,context,expected", [(Store(),4096,"no_match"),
    (Store(fail=True),4096,"unavailable"),(Store([row()]),256,"budget_exceeded")])
def test_fallback_preserves_prompt(store,context,expected):
    prompt = "original"
    assert k.prepare(store, LiveGuardian(), 0, prompt, context, 128) == (prompt, {"status":expected,"references":0})


def test_guarded_success():
    async def scenario():
        async def operation():
            return "ok"
        assert await k.guarded(LiveGuardian(), 0, operation) == "ok"
    asyncio.run(scenario())


@pytest.mark.parametrize("revocation", ["epoch", "policy", "stop"])
def test_guarded_revocation_cancels(revocation):
    async def scenario():
        g = LiveGuardian()
        cancelled = asyncio.Event()
        async def operation():
            try:
                if revocation == "epoch":
                    g.epoch += 1
                elif revocation == "policy":
                    g.denied.add("learning.read")
                else:
                    g.stopped = True
                await asyncio.Future()
            finally:
                cancelled.set()
        with pytest.raises(PermissionError):
            await k.guarded(g, 0, operation)
        assert cancelled.is_set()
    asyncio.run(scenario())


def test_denied_never_invokes_provider():
    async def scenario():
        g = LiveGuardian()
        g.denied.add("memory.read")
        async def operation():
            pytest.fail("provider called without permission")
        with pytest.raises(PermissionError):
            await k.guarded(g, 0, operation)
    asyncio.run(scenario())
