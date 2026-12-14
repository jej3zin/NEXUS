"""Review a project proposal against an explicit criterion and dated Workspace evidence."""

from contextlib import closing
from datetime import date, datetime, timezone
import hashlib
import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

from nexus.cognition import evidence_report
from nexus.workspace_collections import check_epoch, connection, guard, snapshot

router = APIRouter(prefix="/api/v1/strategy")
Reference = Annotated[str, StringConstraints(min_length=1, max_length=64)]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
REVIEW_LIMIT = 100


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Observation(Input):
    note_id: Reference
    stance: Literal["supports", "opposes"]
    since: date
    until: date | None = None

    @model_validator(mode="after")
    def valid_period(self):
        if self.until is not None and self.until < self.since:
            raise ValueError("Invalid evidence period")
        return self


class Proposal(Input):
    project_id: UUID
    decision_id: Reference
    criterion: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    as_of: date
    observations: Annotated[list[Observation], Field(max_length=8)]

    @model_validator(mode="after")
    def unique_sources(self):
        ids = [row.note_id for row in self.observations]
        if len(ids) != len(set(ids)):
            raise ValueError("Use one independent note per observation")
        return self


class Record(Input):
    proposal: Proposal
    preview_digest: Digest
    conclusion: Literal["endorsed", "rejected", "deferred"]
    reason: Reason
    confirmed: StrictBool


def digest(value):
    raw = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def classify(proposal):
    """Compare dated assertions of the same human-selected project criterion."""
    observations = proposal.observations
    active, overlapping, separated = [], [], []
    for index, row in enumerate(observations):
        if row.since <= proposal.as_of <= (row.until or date.max):
            active.append({
                "id": f"note-{index}", "claim": "criterion", "stance": row.stance,
                "source": row.note_id, "statement": proposal.criterion,
            })
        for other in observations[:index]:
            if other.stance != row.stance:
                same_period = max(row.since, other.since) <= min(row.until or date.max, other.until or date.max)
                (overlapping if same_period else separated).append([other.note_id, row.note_id])
    report = evidence_report(active)
    state = "insufficient_evidence"
    if report:
        if report[0]["status"] == "conflicting":
            state = "conflict"
        elif report[0]["supports"]:
            state = "supports"
        else:
            state = "opposes"
    return {"state": state, "overlapping_opposition": overlapping, "different_periods": separated}


def permits(request, write=False):
    guardian = request.app.state.core.guardian
    epoch = guardian.epoch
    for action in ("projects.read", "workspace.read", "cognition.analyze"):
        guard(guardian, action)
    if write:
        guard(guardian, "workspace.write")
    check_epoch(guardian, epoch)
    return epoch


def sources(db, project_id):
    row = db.execute("SELECT objective,state FROM strategic_projects WHERE id=?", (str(project_id),)).fetchone()
    if row is None:
        raise HTTPException(404, "Project unavailable")
    decisions = snapshot(db, "decisions")["items"]
    notes = snapshot(db, "notes")["items"]
    return {"id": str(project_id), "objective": row[0], "state": row[1]}, {
        d["id"]: d for d in decisions
    }, {n["id"]: n for n in notes if not n.get("archived")}


def note_digest(note):
    # Ignore UI history and timestamps. Include associations and tags used to contextualize the text.
    return digest({k: note.get(k, "") for k in (
        "id", "title", "markdown", "projectId", "decisionId", "memoryId", "taskKey", "tags")})


def current_revision(db, project):
    return db.execute("SELECT coalesce(max(revision),0) FROM strategic_reviews WHERE project_id=?",
                      (str(project),)).fetchone()[0]


def preview(db, proposal, epoch, session):
    project, decisions, notes = sources(db, proposal.project_id)
    decision = decisions.get(proposal.decision_id)
    if decision is None or any(row.note_id not in notes for row in proposal.observations):
        raise HTTPException(409, "Decision or evidence unavailable")
    bindings = {row.note_id: note_digest(notes[row.note_id]) for row in proposal.observations}
    analysis = classify(proposal)
    if project["state"] in ("cancelled", "superseded"):
        analysis["state"] = "inactive_project"
    record = {
        "proposal": proposal.model_dump(mode="json"), "objective_digest": digest(project["objective"]),
        "project_state": project["state"], "decision_digest": digest(decision),
        "evidence": bindings, "analysis": analysis,
    }
    revision = current_revision(db, proposal.project_id)
    fingerprint = digest({"review": record, "revision": revision, "guardian_epoch": epoch, "session": session})
    shown = {"objective": project["objective"], "decision": decision, "notes": [
        {"id": row.note_id, "title": notes[row.note_id]["title"], "markdown": notes[row.note_id]["markdown"]}
        for row in proposal.observations
    ]}
    return record, fingerprint, shown


@router.get("/{project_id}")
def context(project_id: UUID, request: Request, before: Annotated[int, Query(ge=1, le=101)] = 101):
    guardian = request.app.state.core.guardian
    with guardian.lock, closing(connection(request)) as db:
        epoch = permits(request)
        db.execute("BEGIN")
        project, decisions, notes = sources(db, project_id)
        history = []
        for revision, raw, conclusion, reason, created_at in db.execute(
            """SELECT revision,review,conclusion,reason,created_at FROM strategic_reviews
               WHERE project_id=? AND revision < ? ORDER BY revision DESC LIMIT 10""", (str(project_id), before)
        ):
            record = json.loads(raw)
            proposal = record["proposal"]
            decision = decisions.get(proposal["decision_id"])
            missing = decision is None or any(i not in notes for i in record["evidence"])
            status = "current"
            if missing:
                status = "unavailable"
            elif (digest(decision) != record["decision_digest"] or
                  any(note_digest(notes[i]) != sha for i, sha in record["evidence"].items()) or
                  digest(project["objective"]) != record["objective_digest"] or project["state"] != record["project_state"]):
                status = "changed"
            history.append({"revision": revision, "conclusion": conclusion, "created_at": created_at,
                            "source_status": status, "author": "local_user",
                            "reason": None if missing else reason, "review": None if missing else record})
        check_epoch(guardian, epoch)
        return {
            "project": project, "decisions": list(decisions.values()),
            "notes": [{"id": n["id"], "title": n["title"]} for n in notes.values()],
            "history": history, "next": history[-1]["revision"] if history and history[-1]["revision"] > 1 else None,
        }


@router.post("/preview")
def preview_alignment(body: Proposal, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock, closing(connection(request)) as db:
        epoch = permits(request)
        db.execute("BEGIN")
        record, fingerprint, shown = preview(db, body, epoch, request.app.state.strategy_session)
        check_epoch(guardian, epoch)
        return {"review": record, "preview_digest": fingerprint, "sources": shown}


@router.post("/reviews", status_code=201)
def record_alignment(body: Record, request: Request):
    if not body.confirmed:
        raise HTTPException(403, "Explicit review required")
    guardian = request.app.state.core.guardian
    with guardian.lock, closing(connection(request)) as db, db:
        epoch = permits(request, write=True)
        db.execute("BEGIN IMMEDIATE")
        record, fingerprint, _ = preview(db, body.proposal, epoch, request.app.state.strategy_session)
        if body.preview_digest != fingerprint:
            raise HTTPException(409, "Sources or history changed; preview again")
        if body.conclusion == "endorsed" and record["analysis"]["state"] != "supports":
            raise HTTPException(409, "An endorsement requires current, unopposed supporting evidence")
        revision = current_revision(db, body.proposal.project_id) + 1
        if revision > REVIEW_LIMIT:
            raise HTTPException(409, "Project review history is full")
        db.execute("""INSERT INTO strategic_reviews
                      (project_id, revision, review, conclusion, reason, created_at)
                      VALUES (?,?,?,?,?,?)""", (str(body.proposal.project_id), revision, json.dumps(record),
                      body.conclusion, body.reason, datetime.now(timezone.utc).isoformat()))
        check_epoch(guardian, epoch)
        try:
            with guardian.authorized_publication(
                epoch,
                ("projects.read", "workspace.read",
                 "cognition.analyze", "workspace.write")
            ):
                db.commit()
        except PermissionError as error:
            raise HTTPException(403, "Strategic review revoked") from error
        return {"revision": revision}
