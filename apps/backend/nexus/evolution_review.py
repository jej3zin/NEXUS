"""Read-only comparison evidence for a generation review."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
import json
import re
import sqlite3
from uuid import UUID

from nexus.model_router import identity
from nexus.specialist_evaluation import BOUNDED_SUITE, EXTENDED_FIXTURES, suite_digest, summarize

_LIMITS = {"num_predict": (32, 64), "num_ctx": (512, 4096), "num_thread": (1, 2)}
_EXTERNAL_GATES = (
    "release_regression", "guardian_audit", "memory_integrity",
    "runtime_compatibility", "integration_authorization",
)


def _text(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.+ -]{1,80}", value)


def _comparison(row, revisions, now):
    identifier, agent, timestamp, raw = row
    value = json.loads(raw)
    if (
        agent not in EXTENDED_FIXTURES or str(UUID(identifier)) != identifier
        or value["suite"] != BOUNDED_SUITE or value["id"] != identifier or value["agent"] != agent
        or value["timestamp"] != timestamp or type(value["profile_revision"]) is not int
        or value["profile_revision"] != revisions[agent]
    ):
        raise ValueError("Incompatible comparison")
    date = datetime.fromisoformat(timestamp)
    if date.tzinfo is None or date > now:
        raise ValueError("Invalid comparison timestamp")
    baseline, candidate = value["baseline"], value["candidate"]
    for model in (baseline, candidate):
        if set(model) != {"name", "digest"}:
            raise ValueError("Invalid model record")
        identity(model["name"], model["digest"])
    if baseline["name"] == candidate["name"] or baseline["digest"] == candidate["digest"]:
        raise ValueError("Identical model pair")
    method = value["methodology"]
    if (
        method["provider"] != "ollama" or method["suite_digest"] != suite_digest(agent, BOUNDED_SUITE)
        or not all(_text(method[key]) for key in ("provider_version", "architecture", "system"))
        or type(method["elapsed_ms"]) is not int or not 0 <= method["elapsed_ms"] <= 120000
    ):
        raise ValueError("Unverifiable methodology")
    options = value["options"]
    if (
        set(options) != {*_LIMITS, "temperature", "seed"}
        or type(options["temperature"]) not in {int, float} or options["temperature"] != 0
        or type(options["seed"]) is not int or options["seed"] != 42
        or any(type(options[key]) is not int or not low <= options[key] <= high
               for key, (low, high) in _LIMITS.items())
    ):
        raise ValueError("Incompatible comparison options")
    first, second = value["baseline_checks"], value["candidate_checks"]
    if len(first) != len(EXTENDED_FIXTURES[agent]) or len(second) != len(first):
        raise ValueError("Incomplete comparison")
    summary = summarize(first, second)
    exhausted = value["budget_exhausted"]
    for side, checks in (("baseline", first), ("candidate", second)):
        if (not isinstance(exhausted[side], list) or len(exhausted[side]) != len(checks)
                or any(type(flag) is not bool or flag and passed for flag, passed in zip(exhausted[side], checks))):
            raise ValueError("Invalid output budget accounting")
    cohort = (baseline["name"], baseline["digest"], candidate["name"], candidate["digest"],
              method["provider_version"], method["system"], method["architecture"])
    return cohort, {
        "id": identifier, "agent": agent, "timestamp": date.astimezone(timezone.utc).isoformat(),
        "options": options, "suite_digest": method["suite_digest"], "profile_revision": value["profile_revision"],
        "elapsed_ms": method["elapsed_ms"], "baseline_budget_exhausted": sum(exhausted["baseline"]),
        "candidate_budget_exhausted": sum(exhausted["candidate"]), **summary,
    }


def _status(runs):
    if any(run["losses"] for run in runs):
        return "regression_observed"
    by_specialist = defaultdict(set)
    for run in runs:
        by_specialist[run["agent"]].add(tuple(sorted(run["options"].items())))
    if set(by_specialist) != set(EXTENDED_FIXTURES):
        return "incomplete_coverage"
    if any(len(options) != 1 for options in by_specialist.values()):
        return "inconsistent_options"
    if not any(run["gains"] for run in runs):
        return "no_gain_observed"
    return "preliminary_gain"


def review(store, now=None):
    now = now or datetime.now(timezone.utc)
    cohorts = defaultdict(list)
    disregarded = 0
    with closing(sqlite3.connect(store.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        revisions = {agent: store.controls.ticket(agent, db) for agent in EXTENDED_FIXTURES
                     if store.controls.enabled(agent, db)}
        rows = db.execute("SELECT id,agent,timestamp,CASE WHEN length(report)<=16384 THEN report END "
                          "FROM specialist_evaluations ORDER BY timestamp DESC,id DESC LIMIT 100")
        for row in rows:
            try:
                key, result = _comparison(row, revisions, now)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                disregarded += 1
                continue
            cohorts[key].append(result)
    candidates = []
    for (baseline, baseline_digest, candidate, candidate_digest, version, system, arch), runs in cohorts.items():
        candidates.append({
            "baseline": {"name": baseline, "digest": baseline_digest},
            "candidate": {"name": candidate, "digest": candidate_digest},
            "provider_version": version, "system": system, "architecture": arch,
            "latest_at": max(run["timestamp"] for run in runs),
            "comparison_status": _status(runs),
            "specialists": sorted({run["agent"] for run in runs}),
            "runs": sorted(runs, key=lambda run: (bool(run["losses"]), run["timestamp"], run["id"]),
                           reverse=True)[:10],
        })
    candidates.sort(key=lambda item: item["latest_at"], reverse=True)
    return {
        "generation": "NX-001",
        "promotion_status": "release_evidence_required",
        "criteria": BOUNDED_SUITE,
        "unverified_gates": list(_EXTERNAL_GATES),
        "disregarded_reports": disregarded,
        "comparisons": candidates[:10],
    }
