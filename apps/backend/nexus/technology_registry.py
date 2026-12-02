"""Read the shipped candidate inventory and record local, revision-specific reviews."""

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/technology-registry")
CATALOG = Path(__file__).resolve().parents[3] / "config/integrations/technology-candidates.json"
TechnologyId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,47}$")]
ReviewState = Literal["in_review", "reviewed", "revoked"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class LicenseEvidence(Contract):
    path: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,100}$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Candidate(Contract):
    id: TechnologyId
    name: str = Field(min_length=1, max_length=80)
    repository: str = Field(pattern=r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    license_reported: str = Field(min_length=1, max_length=120)
    strategy: Literal["reference-only", "existing-provider", "optional-provider", "optional-adapter"]
    related_prs: list[Annotated[int, Field(gt=0)]] = Field(max_length=32)
    scope: str = Field(min_length=1, max_length=512)
    release: str = Field(min_length=1, max_length=128)
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    license_evidence: LicenseEvidence
    license_verified: bool
    security_reviewed: bool
    enabled: bool

    @model_validator(mode="after")
    def passive_inventory(self):
        if self.enabled or self.repository.split("/")[-1] in (".", ".."):
            raise ValueError("Invalid candidate")
        return self

    def digest(self):
        encoded = json.dumps(self.model_dump(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return sha256(encoded.encode()).hexdigest()


class Catalog(Contract):
    schema_version: Literal[2]
    status: Literal["candidate-inventory-not-runtime-config"]
    note: str = Field(max_length=800)
    technologies: list[Candidate] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_ids(self):
        if len({item.id for item in self.technologies}) != len(self.technologies):
            raise ValueError("Duplicate technology ID")
        return self


def inventory():
    try:
        with CATALOG.open("rb") as handle:
            data = handle.read(256 * 1024 + 1)
        if len(data) > 256 * 1024:
            raise ValueError("Oversized technology inventory")
        return Catalog.model_validate_json(data)
    except (OSError, ValueError) as error:
        raise HTTPException(503, "Technology inventory unavailable") from error


class Review(Contract):
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_event: int = Field(ge=0)
    state: ReviewState
    rationale: str = Field(min_length=1, max_length=500)
    confirmed: bool


def database(request):
    return sqlite3.connect(request.app.state.db.as_uri() + "?mode=rw", uri=True, timeout=1)


def last_review(db, tech_id, digest):
    row = db.execute(
        "SELECT event, state FROM technology_reviews WHERE technology=? AND digest=? ORDER BY event DESC LIMIT 1",
        (tech_id, digest),
    ).fetchone()
    return row if row else (0, "candidate")


@router.get("")
def technology_catalog(request: Request):
    authorize(request, "technology.read")
    catalog = inventory()
    with closing(database(request)) as db:
        db.execute("BEGIN")
        items = []
        for item in catalog.technologies:
            digest = item.digest()
            event, state = last_review(db, item.id, digest)
            items.append({**item.model_dump(), "digest": digest, "last_event": event, "review_state": state})
    return {"schema_version": catalog.schema_version, "technologies": items}


@router.get("/{technology}/history")
def technology_history(technology: TechnologyId, request: Request, before: int | None = Query(default=None, gt=0)):
    authorize(request, "technology.read")
    with closing(database(request)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            "SELECT event, revision, digest, state, rationale, created_at FROM technology_reviews"
            " WHERE technology=? AND (? IS NULL OR event < ?) ORDER BY event DESC LIMIT 26",
            (technology, before, before),
        ).fetchall()
    return {"items": [dict(row) for row in rows[:25]], "next": rows[24]["event"] if len(rows) > 25 else None}


@router.post("/{technology}/reviews", status_code=201)
def record_review(technology: TechnologyId, review: Review, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "technology.review")
        if not review.confirmed:
            raise HTTPException(403, "Review requires confirmation")
        if not review.rationale.strip():
            raise HTTPException(422, "Review requires a rationale")
        candidate = next((item for item in inventory().technologies if item.id == technology), None)
        if candidate is None:
            raise HTTPException(404, "Technology unavailable")
        if candidate.digest() != review.digest:
            raise HTTPException(409, "Inventory changed")
        with closing(database(request)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            event, state = last_review(db, technology, review.digest)
            if event != review.expected_event or state == review.state:
                raise HTTPException(409, "Review changed")
            if review.state == "reviewed" and state != "in_review":
                raise HTTPException(409, "Open a review before concluding it")
            cursor = db.execute(
                "INSERT INTO technology_reviews(technology,revision,digest,state,rationale,created_at)"
                " VALUES(?,?,?,?,?,?)",
                (technology, candidate.revision, review.digest, review.state, review.rationale.strip(),
                 datetime.now(timezone.utc).isoformat()),
            )
            return {"event": cursor.lastrowid, "state": review.state}
