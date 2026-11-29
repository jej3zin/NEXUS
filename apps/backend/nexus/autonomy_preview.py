"""Review a bounded proposal before any execution is considered."""

from contextlib import closing
import json
import sqlite3
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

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


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=0, le=50, strict=True)
    confirmed: StrictBool
    proposal: AutonomyPreview


class Restore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=1, le=50, strict=True)
    revision: int = Field(ge=1, le=50, strict=True)
    confirmed: StrictBool


def read_revision(path) -> dict | None:
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        table = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='autonomy_reviews'"
        ).fetchone()
        if not table:
            return None
        row = db.execute("SELECT revision, proposal FROM autonomy_reviews ORDER BY revision DESC LIMIT 1").fetchone()
        return {"revision": row[0], "proposal": json.loads(row[1])} if row else None


def append_revision(path, action: Approval | Restore) -> dict:
    if not action.confirmed:
        raise PermissionError("Explicit confirmation required")

    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS autonomy_reviews (revision INTEGER PRIMARY KEY, proposal TEXT NOT NULL)")
        current = db.execute("SELECT coalesce(max(revision), 0) FROM autonomy_reviews").fetchone()[0]
        if current != action.expected_revision or current >= 50:
            raise ValueError("Stale revision or review history is full")
        if isinstance(action, Restore):
            previous = db.execute(
                "SELECT proposal FROM autonomy_reviews WHERE revision < ? AND revision = ?",
                (current, action.revision),
            ).fetchone()
            if previous is None:
                raise ValueError("Prior revision does not exist")
            proposal = AutonomyPreview.model_validate_json(previous[0])
        else:
            proposal = action.proposal
        if review_proposal(proposal)["status"] != "needs_review":
            raise ValueError("Proposal exceeds its time budget")

        db.execute("INSERT INTO autonomy_reviews VALUES (?, ?)", (current + 1, proposal.model_dump_json()))
        return {"revision": current + 1, "proposal": proposal.model_dump()}
