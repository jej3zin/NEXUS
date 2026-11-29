"""Evaluate explicitly supplied forecasts against time-bounded evidence."""

from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

from nexus.cognition_logic import diagnostics

Source = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class BacktestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Observation(BacktestInput):
    source: Source
    observed_at: AwareDatetime
    available_at: AwareDatetime
    value: StrictBool


class Outcome(BacktestInput):
    value: StrictBool
    observed_at: AwareDatetime


class ForecastCase(BacktestInput):
    case_id: Source
    cutoff: AwareDatetime
    horizon: AwareDatetime
    probability: float = Field(ge=0, le=1, strict=True, allow_inf_nan=False)
    observations: list[Observation] = Field(max_length=10)
    outcome: Outcome | None = None


class Backtest(BacktestInput):
    as_of: AwareDatetime
    cohort: Source
    cases: list[ForecastCase] = Field(min_length=1, max_length=100)
    revoked_sources: set[Source] = Field(default_factory=set, max_length=100)

    @model_validator(mode="after")
    def unique_cases(self):
        if len({case.case_id for case in self.cases}) != len(self.cases):
            raise ValueError("Duplicate forecast case identifier")
        return self


def exclusion_reason(case, as_of, revoked_sources):
    if not case.cutoff < case.horizon or case.cutoff > as_of:
        return "invalid_window"
    if not case.observations:
        return "missing_observations"
    if any(item.source in revoked_sources for item in case.observations):
        return "revoked_source"
    if any(not item.observed_at <= item.available_at <= case.cutoff for item in case.observations):
        return "observation_unavailable_at_cutoff"
    if case.outcome is None or case.outcome.observed_at > as_of:
        return "outcome_not_available"
    if case.outcome.observed_at < case.horizon:
        return "outcome_before_horizon"
    return None


def evaluate_backtest(body: Backtest) -> dict:
    eligible = []
    excluded = []
    for case in body.cases:
        reason = exclusion_reason(case, body.as_of, body.revoked_sources)
        if reason:
            excluded.append({"case_id": case.case_id, "reason": reason})
        else:
            eligible.append({"probability": case.probability, "outcome": case.outcome.value})

    return {
        "cohort": body.cohort,
        "as_of": body.as_of,
        "submitted": len(body.cases),
        "excluded": excluded,
        "metrics": diagnostics(eligible),
    }
