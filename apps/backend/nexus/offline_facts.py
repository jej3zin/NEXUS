"""Explicit read-only questions using P01 facts. No inference or fallback."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from nexus.operational_capabilities import operational_answer

router = APIRouter()
ACTIONS = ("chat.generate", "guardian.read", "resources.read")


class LocalQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    question: str = Field(min_length=1, max_length=400)


@router.post("/operational/facts")
async def offline_facts(body: LocalQuestion, request: Request):
    state = request.app.state
    guardian = state.core.guardian
    try:
        epoch = guardian.epoch
        for action in ACTIONS:
            guardian.require(action)
        answer = operational_answer(body.question, state)
        with guardian.authorized_publication(epoch, ACTIONS):
            if not answer:
                raise HTTPException(422, "Unsupported operational question")
            return {"source": "local_operational_facts", "answer": answer,
                    "inference": False, "authorization_to_execute": False}
    except PermissionError:
        raise HTTPException(403, "Forbidden") from None
