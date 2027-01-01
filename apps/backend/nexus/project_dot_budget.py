"""Durable project Dot reservations, independent of measurement retention."""
from contextlib import closing

from nexus.agent_budget import BudgetConflict

# At most 60 admissions with the largest supported specialist profile.
LIMITS = {"dot_time_seconds": 60 * 120, "dot_tokens": 60 * (4096 + 512)}


def validate_limits(plan):
    for field, maximum in LIMITS.items():
        if field in plan and (type(plan[field]) is not int or not 1 <= plan[field] <= maximum):
            raise ValueError("Invalid project Dot limit")


def _balance(limit, used):
    return {"limit": limit, "used": used, "remaining": max(0, limit - used),
            "warning": used * 5 >= limit * 4}


def balances(db, project, plan, admissions):
    """Omit for older plans. Null means ownership or accounting cannot be verified."""
    if not LIMITS.keys() & plan.keys():
        return {}
    unavailable = {"dot_budget": None}
    try:
        validate_limits(plan)
    except ValueError:
        return unavailable
    if admissions is None:
        return unavailable
    count, matched, wall, tokens, open_count, partial = db.execute("""
        SELECT count(*), count(*) FILTER (WHERE CASE WHEN json_valid(b.intent)
                   THEN json_extract(b.intent,'$.project_ref.project_id') = r.project_id END),
               coalesce(sum(wall_us),0), coalesce(sum(tokens),0),
               count(*) FILTER (WHERE status='held'), count(*) FILTER (WHERE status='partial')
        FROM project_dot_reservations r LEFT JOIN agent_dot_bindings b ON b.task_id=r.task_id
        WHERE r.project_id=?""", (project,)).fetchone()
    if count != admissions["used"] or count != matched:
        return unavailable
    result = {"held": open_count, "partial": partial}
    if "dot_time_seconds" in plan:
        result["wall_us"] = _balance(plan["dot_time_seconds"] * 1000000, wall)
    if "dot_tokens" in plan:
        result["tokens"] = _balance(plan["dot_tokens"], tokens)
    return {"dot_budget": result}


def reservation(db, project, plan, admissions, profile):
    report = balances(db, project, plan, admissions)
    if not report:
        return None
    budget = report["dot_budget"]
    if budget is None:
        raise BudgetConflict("dot_ledger", "Project accounting unavailable")
    wall = profile["timeout_seconds"] * 1000000
    tokens = profile["context_tokens"] + profile["output_tokens"]
    if "wall_us" in budget:
        wall = min(wall, budget["wall_us"]["remaining"])
        if not wall:
            raise BudgetConflict("dot_time", "Project time exhausted")
    if "tokens" in budget and budget["tokens"]["remaining"] < tokens:
        raise BudgetConflict("dot_tokens", "Project cannot cover this specialist profile")
    return wall, tokens


def runtime_profile(store, task, project, profile):
    """Cap the existing deadline. Never silently shrink the reviewed context."""
    from nexus.projects import ProjectStore
    with closing(store.connect()) as db:
        db.execute("BEGIN")
        plan = ProjectStore.metadata(db, project)
        if not LIMITS.keys() & plan.keys():
            return profile
        row = db.execute("""SELECT wall_us, tokens FROM project_dot_reservations
                            WHERE task_id=? AND project_id=? AND status='held'""",
                         (task, project)).fetchone()
        if not row or row["tokens"] != profile["context_tokens"] + profile["output_tokens"]:
            raise BudgetConflict("dot_ledger", "Project reservation unavailable")
        return dict(profile, timeout_seconds=min(profile["timeout_seconds"], row["wall_us"] / 1000000))


def settle(db, task, wall_us, prompt, output):
    # Only one call per project Dot. Missing counters keep at least the full
    # token reservation. An observed overrun must never create spare capacity.
    complete = prompt is not None and output is not None
    known = (prompt or 0) + (output or 0)
    db.execute("""UPDATE project_dot_reservations SET wall_us=?,
                  tokens=CASE WHEN ? THEN ? ELSE max(tokens,?) END, status=?
                  WHERE task_id=? AND status='held'""",
               (wall_us, complete, known, known, "measured" if complete else "partial", task))
