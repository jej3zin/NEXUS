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
