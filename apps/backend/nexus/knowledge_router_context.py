"""Opt-in approved knowledge for unstructured local inference."""
import asyncio
import json

from nexus.knowledge_consultation import ACTIONS, INSTRUCTIONS, load


def require_scope(task, mode):
    if task not in {"chat", "reasoning"} or mode not in {"offline", "balanced", "performance", "economy", "development"}:
        raise PermissionError("Knowledge context not allowed for this route")


def prepare(store, guardian, epoch, prompt, context, output):
    payload = load(store, guardian, epoch, prompt)
    if not payload["knowledge_excerpts"]:
        return prompt, {"status": payload["knowledge_status"], "references": 0}
    enriched = INSTRUCTIONS + " Answer user_message in the following JSON:\n" + json.dumps(
        {"user_message": prompt, **payload}, ensure_ascii=False, allow_nan=False)
    # Conservative byte budget, not a model-specific token count. Never truncate
    # the caller's prompt to make room for optional references.
    if len(enriched.encode("utf-8")) > min(16000, max(0, context - output - 256)):
        return prompt, {"status": "budget_exceeded", "references": 0}
    return enriched, {"status": "matched", "references": len(payload["knowledge_excerpts"])}


def check(guardian, epoch):
    with guardian.authorized_publication(epoch, ACTIONS):
        pass


async def guarded(guardian, epoch, operation):
    """Cancel provider work if knowledge access is revoked during inference."""
    check(guardian, epoch)
    pending = asyncio.create_task(operation())
    try:
        while not pending.done():
            await asyncio.wait({pending}, timeout=0.1)
            with guardian.lock:
                if (guardian.epoch != epoch or guardian.status()["stopped"]
                        or any(guardian.policy.evaluate(action) != "allow" for action in ACTIONS)):
                    raise PermissionError("Knowledge access revoked")
        check(guardian, epoch)
        return pending.result()
    finally:
        if not pending.done():
            pending.cancel()
        await asyncio.gather(pending, return_exceptions=True)
