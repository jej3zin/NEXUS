"""Durable project Dot reservations, independent of measurement retention."""
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
import json
import sqlite3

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


@dataclass(frozen=True, slots=True)
class LedgerTotals:
    """Totals before releases. Never sufficient to authorize an admission."""
    wall_us: int
    tokens: int
    held: int
    partial: int


def read_totals(db, project, plan, admissions) -> LedgerTotals | dict:
    """Check every reservation, including orphans outside the binding query.
    Older plans and invalid ledgers return their final empty or null projection.
    """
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
    return LedgerTotals(wall, tokens, open_count, partial)


def balances(db, project, plan, admissions, dots=None):
    """Admission always reads and reconciles the live ledger in the writer transaction.
    Also retain this full query for diagnostic reads above the admission cap.
    """
    totals = read_totals(db, project, plan, admissions)
    if not isinstance(totals, LedgerTotals):
        return totals
    rows = db.execute("""
            SELECT r.task_id,r.wall_us,r.tokens,r.status,d.phase,d.changed_at,d.binding_sha256,
                   b.intent,b.review_id,t.state,t.result,t.agent,t.goal,
                   EXISTS(SELECT 1 FROM agent_inference_usage u WHERE u.task_id=r.task_id) AS sampled
            FROM project_dot_reservations r JOIN project_dot_dispatch d USING(task_id)
            JOIN agent_dot_bindings b USING(task_id) LEFT JOIN agent_tasks t ON t.id=r.task_id
            WHERE r.project_id=? AND d.phase IN ('cancelled','failed','interrupted')""", (project,))

    def load_held():
        return dict(db.execute("""
            SELECT r.task_id, CASE WHEN d.phase='started' THEN 'started' ELSE 'unknown' END
            FROM project_dot_reservations r LEFT JOIN project_dot_dispatch d USING(task_id)
            WHERE r.project_id=? AND r.status='held'""", (project,)))

    return _reconcile(plan, totals, ((row, row["sampled"]) for row in rows), load_held, dots)


def audit_balances(plan, totals, rows, annotations, dots):
    """Use the complete bounded snapshot, not just the displayed executions."""
    releases = ((row, "usage" in annotations[row["task_id"]]) for row in rows
                if row["phase"] in {"cancelled", "failed", "interrupted"})

    def load_held():
        return {row["task_id"]: "started" if row["phase"] == "started" else "unknown"
                for row in rows if row["status"] == "held"}

    return _reconcile(plan, totals, releases, load_held, dots)


def _reconcile(plan, totals, candidates, load_held, dots):
    # A release is a terminal decision, never a credit to add to the balance.
    # Only annotate the visible details once every release has been verified.
    wall, tokens = totals.wall_us, totals.tokens
    releases = {}
    unavailable = {"dot_budget": None}
    for row, sampled in candidates:
        if (not 1 <= row["wall_us"] <= 120000000 or not 544 <= row["tokens"] <= 4608
                or row["status"] != "held" or row["phase"] != row["state"] or row["result"] is not None
                or sampled or not isinstance(row["intent"], str)
                or sha256(row["intent"].encode()).hexdigest() != row["binding_sha256"]):
            return unavailable
        binding = json.loads(row["intent"])
        if (binding["review_id"] != row["review_id"] or binding["agent"] != row["agent"]
                or not isinstance(row["goal"], str)
                or sha256(row["goal"].encode()).hexdigest() != binding["goal_sha256"]):
            return unavailable
        wall -= row["wall_us"]
        tokens -= row["tokens"]
        releases[row["task_id"]] = {"reason": row["phase"], "at": row["changed_at"],
                                     "wall_us": row["wall_us"], "tokens": row["tokens"]}
    held = load_held() if dots and totals.held > len(releases) else {}
    for dot in dots or ():
        if dot["execution_id"] in releases:
            dot["reservation_release"] = releases[dot["execution_id"]]
        elif (dot["execution_id"] in held and dot["state"] in
              {"failed", "interrupted", "cancelled", "completed"}):
            dot["reservation_retained"] = held[dot["execution_id"]]
    result = {"held": totals.held - len(releases), "partial": totals.partial, "released": len(releases)}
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


def begin_dispatch(store, task, binding):
    """Serialize the last no-send boundary with cancellation and recovery."""
    from nexus.projects import ProjectStore
    project = binding["project_ref"]["project_id"]
    try:
        with closing(store.connect()) as db, db:
            db.execute("PRAGMA busy_timeout=150")
            db.execute("BEGIN IMMEDIATE")
            if not LIMITS.keys() & ProjectStore.metadata(db, project).keys():
                return
            intent = json.dumps(binding, sort_keys=True, separators=(",", ":"))
            changed = db.execute("""
                UPDATE project_dot_dispatch SET phase='started',
                    changed_at=strftime('%Y-%m-%dT%H:%M:%f+00:00','now')
                WHERE task_id=? AND phase='pending' AND binding_sha256=?
                  AND EXISTS (SELECT 1 FROM project_dot_reservations r
                              JOIN agent_dot_bindings b USING(task_id)
                              JOIN agent_tasks t ON t.id=r.task_id
                              WHERE r.task_id=? AND r.project_id=? AND r.status='held'
                                AND t.state='running' AND b.intent=? AND b.review_id=?)""",
                (task, sha256(intent.encode()).hexdigest(), task, project, intent, binding["review_id"]))
            if changed.rowcount != 1:
                raise BudgetConflict("dot_ledger", "Project dispatch unavailable")
    except sqlite3.Error as error:
        raise BudgetConflict("dot_ledger", "Project dispatch unavailable") from error


def settle(db, task, wall_us, prompt, output):
    # Only one call per project Dot. Missing counters keep at least the full
    # token reservation. An observed overrun must never create spare capacity.
    complete = prompt is not None and output is not None
    known = (prompt or 0) + (output or 0)
    db.execute("""UPDATE project_dot_reservations SET wall_us=?,
                  tokens=CASE WHEN ? THEN ? ELSE max(tokens,?) END, status=?
                  WHERE task_id=? AND status='held'
                    AND EXISTS (SELECT 1 FROM project_dot_dispatch d
                                WHERE d.task_id=project_dot_reservations.task_id AND d.phase='started')""",
               (wall_us, complete, known, known, "measured" if complete else "partial", task))
