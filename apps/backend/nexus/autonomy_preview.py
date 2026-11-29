"""Review a bounded proposal before any execution is considered."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

StepKind = Literal["review", "document", "verify"]
REVIEW_QUESTIONS = {
    "review": "Quais informações precisam ser lidas e quais ficam fora do escopo?",
    "document": "Quais documentos seriam alterados e como a alteração seria revisada?",
    "verify": "Qual resultado confirma a tarefa e o que deve fazer a verificação parar?",
}


class ProposedStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: StepKind
    minutes: int = Field(ge=1, le=60, strict=True)


class AutonomyPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    objective: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    budget_minutes: int = Field(ge=1, le=120, strict=True)
    steps: list[ProposedStep] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def unique_steps(self):
        if len({step.kind for step in self.steps}) != len(self.steps):
            raise ValueError("Duplicate step category")
        return self


def review_proposal(body: AutonomyPreview) -> dict:
    estimated_minutes = sum(step.minutes for step in body.steps)
    return {
        "objective": body.objective,
        "estimated_minutes": estimated_minutes,
        "budget_minutes": body.budget_minutes,
        "status": "needs_review" if estimated_minutes <= body.budget_minutes else "over_budget",
        "steps": [{
            "kind": step.kind, "minutes": step.minutes, "review_question": REVIEW_QUESTIONS[step.kind],
        } for step in body.steps],
    }
