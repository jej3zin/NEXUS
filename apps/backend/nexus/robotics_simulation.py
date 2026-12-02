"""Deterministic tabletop grid simulator. Every position is a virtual cell."""

from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/robotics")
Movement = Literal["north", "south", "east", "west", "wait"]
Coordinate = Annotated[int, Field(strict=True, ge=0, le=7)]
Point = tuple[Coordinate, Coordinate]
Failure = Literal["interlock_open", "telemetry_lost", "emergency_stop"]

DELTAS = {"north": (0, 1), "south": (0, -1), "east": (1, 0), "west": (-1, 0), "wait": (0, 0)}


class SimulationFault(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Failure
    before_step: int = Field(strict=True, ge=1, le=64)


class GridPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    moves: list[Movement] = Field(min_length=1, max_length=64)
    obstacles: list[Point] = Field(default_factory=list, max_length=32)
    fault: SimulationFault | None = None

    @model_validator(mode="after")
    def check_field(self):
        occupied = set(self.obstacles)
        if len(occupied) != len(self.obstacles) or (0, 0) in occupied:
            raise ValueError("Obstacles must be distinct and leave the starting cell free")
        if self.fault and self.fault.before_step > len(self.moves):
            raise ValueError("Fault must refer to a step in the plan")
        return self


def trace_plan(plan: GridPlan):
    x, y = 0, 0
    occupied = set(plan.obstacles)
    trace = [(x, y)]
    reason = None
    for step, move in enumerate(plan.moves, start=1):
        if plan.fault and step == plan.fault.before_step:
            reason = plan.fault.kind
            break
        dx, dy = DELTAS[move]
        target = x + dx, y + dy
        if not all(0 <= coordinate <= 7 for coordinate in target):
            reason = "boundary"
            break
        if target in occupied:
            reason = "obstacle"
            break
        x, y = target
        trace.append(target)
    return {"version": 1, "mode": "simulation", "trace": trace,
            "completed": len(trace) - 1, "stopped_before": len(trace) if reason else None,
            "reason": reason}


@router.post("/grid-simulation")
def simulate(plan: GridPlan, request: Request):
    with request.app.state.core.guardian.lock:
        authorize(request, "robotics.simulate")
        return trace_plan(plan)
