"""Passive technology inventory; never grants runtime authority."""
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class LicenseEvidence(Contract):
    path: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,100}$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Candidate(Contract):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,47}$")
    name: str = Field(min_length=1, max_length=80)
    repository: str = Field(
        pattern=r"^https://github[.]com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$"
    )
    license_reported: str = Field(min_length=1, max_length=120)
    strategy: Literal[
        "reference-only", "existing-provider",
        "optional-provider", "optional-adapter"
    ]
    related_prs: list[Annotated[int, Field(gt=0)]] = Field(max_length=32)
    scope: str = Field(min_length=1, max_length=512)
    release: str = Field(min_length=1, max_length=128)
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    license_evidence: LicenseEvidence
    license_verified: Literal[False]
    security_reviewed: Literal[False]
    enabled: Literal[False]


class Catalog(Contract):
    schema_version: Literal[2]
    status: Literal["candidate-inventory-not-runtime-config"]
    note: str = Field(max_length=800)
    technologies: list[Candidate] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [item.id for item in self.technologies]

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate technology ID")

        return self


CATALOG = Path(__file__).with_name("technology-candidates.json")


def inventory():
    with CATALOG.open("rb") as handle:
        raw = handle.read(262145)

    if len(raw) > 262144:
        raise ValueError("Oversized inventory")

    return Catalog.model_validate_json(raw).model_dump()


from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3


class TechnologyReview(Contract):
    technology: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,47}$")
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_event: int = Field(ge=0)
    state: Literal["in_review", "reviewed", "revoked"]
    rationale: str = Field(min_length=1, max_length=500)
    confirmed: bool


def identity(item):
    raw = json.dumps(
        item, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")
    ).encode("utf-8")

    return sha256(raw).hexdigest()


def latest(db, technology, digest):
    return db.execute(
        "SELECT event,state FROM technology_reviews "
        "WHERE technology=? AND digest=? "
        "ORDER BY event DESC LIMIT 1",
        (technology, digest)
    ).fetchone() or (0, "candidate")


def reviewed_inventory(path):
    result = inventory()

    with closing(sqlite3.connect(
        path.as_uri() + "?mode=ro", uri=True, timeout=1
    )) as db:
        db.execute("BEGIN")

        for item in result["technologies"]:
            digest = identity(item)
            event, state = latest(db, item["id"], digest)

            item.update(
                digest=digest,
                last_event=event,
                review_state=state
            )

    return result


def record_review(path, guardian, review):
    if not review.confirmed:
        raise PermissionError("Confirmation required")

    rationale = review.rationale.strip()

    if not rationale:
        raise ValueError("Rationale required")

    candidate = next((
        item for item in inventory()["technologies"]
        if item["id"] == review.technology
    ), None)

    if candidate is None or identity(candidate) != review.digest:
        raise ValueError("Candidate changed")

    epoch = guardian.epoch
    guardian.require("integrations.read")
    guardian.require("integrations.write")

    with guardian.authorized_publication(
        epoch, ("integrations.read", "integrations.write")
    ):
        with closing(sqlite3.connect(
            path.as_uri() + "?mode=rw", uri=True, timeout=1
        )) as db, db:

            db.execute("BEGIN IMMEDIATE")

            event, state = latest(
                db, review.technology, review.digest
            )

            if event != review.expected_event or state == review.state:
                raise ValueError("Review changed")

            if review.state == "reviewed" and state != "in_review":
                raise ValueError("Open review first")

            if db.execute(
                "SELECT COUNT(*) FROM technology_reviews"
            ).fetchone()[0] >= 10000:
                raise ValueError("Review capacity reached")

            cursor = db.execute(
                "INSERT INTO technology_reviews "
                "(technology,revision,digest,state,rationale,created_at) "
                "VALUES(?,?,?,?,?,?)",
                (
                    review.technology, candidate["revision"],
                    review.digest, review.state, rationale,
                    datetime.now(timezone.utc).isoformat()
                )
            )

            return {
                "event": cursor.lastrowid,
                "state": review.state,
                "activation_allowed": False
            }


def review_history(path, technology, before=None):
    with closing(sqlite3.connect(
        path.as_uri() + "?mode=ro", uri=True, timeout=1
    )) as db:
        db.row_factory = sqlite3.Row

        rows = db.execute(
            "SELECT event,revision,digest,state,rationale,created_at "
            "FROM technology_reviews WHERE technology=? "
            "AND (? IS NULL OR event < ?) "
            "ORDER BY event DESC LIMIT 26",
            (technology, before, before)
        ).fetchall()

        return {
            "items": [dict(row) for row in rows[:25]],
            "next": rows[24]["event"] if len(rows) > 25 else None
        }
