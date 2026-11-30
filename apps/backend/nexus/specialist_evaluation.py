"""Small reproducible specialist benchmark; not a general intelligence score."""
from contextlib import closing
from datetime import datetime, timezone
import json
from uuid import uuid4
from nexus.schema_objects import initialize_domain

SUITE = "specialist-exact-v1"
# Synthetic, fixed questions. No personal data, memory retrieval or tools.
FIXTURES = {
    "planner": (
        ("A must finish before B; B before C. Return the order as three uppercase letters, no spaces.", "ABC"),
        ("X and Y must both finish before Z. Which single task must be last? Return one uppercase letter.", "Z"),
        ("A takes 2 minutes and B takes 3 minutes after A. Return total minutes as digits only.", "5"),
    ),
    "archivist": (
        ("Records: A=finance, B=health, C=finance. Return the finance record IDs in alphabetical order, no spaces.", "AC"),
        ("Record X has date 2025-01-01, Y has 2024-12-31. Which is older? Return one uppercase letter.", "Y"),
        ("IDs in order: A, B, A, C, B. Remove duplicates retaining first occurrence. Return IDs without spaces.", "ABC"),
    ),
    "reviewer": (
        ("Claim: all 5 checks passed. Evidence: 4 passed, 1 failed. Return SUPPORTED or CONTRADICTED.", "CONTRADICTED"),
        ("Evidence only reports the color of a box. Claim: it weighs 2 kg. Return SUPPORTED or UNKNOWN.", "UNKNOWN"),
        ("Expected total 12, recorded components 5 and 6. Return MATCH or MISMATCH.", "MISMATCH"),
    ),
}


def score(agent, answers):
    fixtures = FIXTURES.get(agent)
    if fixtures is None or len(answers) != len(fixtures):
        raise ValueError("Invalid evaluation")
    return [isinstance(answer, str) and answer.strip() == expected
            for (_, expected), answer in zip(fixtures, answers)]


def summarize(baseline, candidate):
    if not baseline or len(baseline) != len(candidate) or any(
        type(value) is not bool for value in (*baseline, *candidate)
    ):
        raise ValueError("Invalid scores")
    gains = sum(not a and b for a, b in zip(baseline, candidate))
    losses = sum(a and not b for a, b in zip(baseline, candidate))
    return {"baseline_passed": sum(baseline), "candidate_passed": sum(candidate),
            "total": len(baseline), "gains": gains, "losses": losses,
            "better_on_suite": gains > 0 and losses == 0}


def record(store, guardian, agent, ticket, epoch, baseline, candidate, options, first, second):
    result = {"id": str(uuid4()), "suite": SUITE, "agent": agent,
              "timestamp": datetime.now(timezone.utc).isoformat(),
              "profile_revision": ticket, "baseline": baseline, "candidate": candidate,
              "options": options, "baseline_checks": first, "candidate_checks": second,
              **summarize(first, second), "model_improvement_verified": False}
    with guardian.lock, closing(store.connect()) as db, db:
        guardian.require("agents.run")
        guardian.require("agents.write")
        guardian.require("models.read")
        guardian.require("chat.generate")
        db.execute("BEGIN IMMEDIATE")
        if guardian.epoch != epoch or guardian.status()["stopped"] or store.controls.ticket(agent, db) != ticket:
            raise PermissionError("Evaluation revoked")
        db.execute("INSERT INTO specialist_evaluations(id,agent,timestamp,report) VALUES(?,?,?,?)",
                   (result["id"], agent, result["timestamp"], json.dumps(result)))
        db.execute("DELETE FROM specialist_evaluations WHERE id IN (SELECT id FROM specialist_evaluations ORDER BY timestamp DESC,id DESC LIMIT -1 OFFSET 100)")
    return result


def history(store, agent):
    if agent not in FIXTURES:
        return []
    with closing(store.connect()) as db:
        return [json.loads(row[0]) for row in db.execute(
            "SELECT report FROM specialist_evaluations WHERE agent=? ORDER BY timestamp DESC,id DESC LIMIT 10", (agent,))]
