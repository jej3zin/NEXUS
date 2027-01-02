"""Read-only project evidence. Digests identify observations, never permissions."""
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from sqlite3 import Row
import json
from uuid import UUID

from nexus.dot_dispatch import validate_binding
from nexus.project_dot import advisory_budget
from nexus.project_dot_budget import LedgerTotals, audit_balances, balances, read_totals
from nexus.agent_usage import attach_usage
from nexus.schema_objects import DOT_OWNER_SQL
from nexus.projects import ProjectStore, checkpoint


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def formal(state, task):
    item = {"task_key": task["key"], "agent": task["definition"]["arguments"]["role"],
            "state": task["state"], "attempts": task["attempts"], "receipt_sha256": None}
    if task["state"] not in ("awaiting_review", "completed"):
        return item
    result = task["result"]
    if task["state"] == "completed" and isinstance(result, dict):
        result = result.get("execution")
    try:
        sources = ProjectStore.verified_handoff(state["id"], task, state["tasks"], result)
        receipt = digest(["formal-v1", state["id"], task["definition"], task["attempts"], result])
    except (ValueError, TypeError, KeyError):
        return dict(item, integrity="invalid")
    return dict(item, receipt_sha256=receipt, sources=[s["task_key"] for s in sources],
                integrity=("digest_match" if "handoff_sha256" in result else
                           "legacy_match" if sources else "no_handoff"))


# Project Dots cannot pause or resume. A retained suffix is not a full trace.
PATHS = (("queued",), ("queued", "running")) + tuple(
    prefix + (end,) for prefix in (("queued",), ("queued", "running"))
    for end in ("interrupted", "cancelled", "failed")
) + (("queued", "running", "completed"), ("queued", "running", "stopping"),
     ("queued", "running", "stopping", "interrupted"),
     ("queued", "running", "stopping", "cancelled"))


def advisory(binding, row, tasks, current, history):
    validate_binding(binding)
    key = binding["project_ref"]["task_key"]
    task = tasks[key]
    ident = row["task_id"]
    if (str(UUID(ident)) != ident or binding["review_id"] != row["review_id"]
            or task["definition"]["arguments"]["role"] != binding["agent"]):
        raise ValueError("Inconsistent delegation")
    if (row["agent"] != binding["agent"]
            or sha256(row["goal"].encode()).hexdigest() != binding["goal_sha256"]):
        raise ValueError("Inconsistent queue entry")
    status, result = row["state"], row["result"]
    if (status == "completed" and (not isinstance(result, str) or not result.strip())
            or status != "completed" and result is not None):
        raise ValueError("Inconsistent publication")
    path = tuple(event["state"] for event in history)
    candidates = [p for p in PATHS if p[-1] == status]
    if (not candidates or any(event["agent"] != binding["agent"] for event in history)
            or (path and not any(p[-len(path):] == path for p in candidates))):
        raise ValueError("Inconsistent event history")
    ref = binding["project_ref"]
    return {"execution_id": ident, "agent": binding["agent"], "task_key": key,
            "checkpoint": ref["checkpoint"], "checkpoint_matches": current == ref["checkpoint"],
            "agent_revision": binding["agent_revision"], "model_revision": binding["model_revision"],
            "state": status, "trace_complete": path in candidates,
            "events": [{k: e[k] for k in ("id", "state", "timestamp")} for e in history],
            "receipt_sha256": digest(["dot-v1", ident, binding, status, result])
            if status == "completed" and path in candidates else None}


def _audit_group(agent):
    return dict(agent=agent, admitted=0, active=0, completed=0, failed=0, interrupted=0,
                cancelled=0, trace_gaps=0, measured=0, partial=0, unmeasured=0, held=0,
                retained=0, released=0, wall_us=0, tokens=0, reserved_us=0, reserved_tokens=0)


def _account(group, row, dot):
    """Reconcile one single-call Dot. Absence after retention is not a measured zero."""
    state = dot["state"]
    active = state in {"queued", "running", "stopping"}
    group["admitted"] += 1
    group["active" if active else state] += 1
    group["trace_gaps"] += int(not dot["trace_complete"])
    status, phase = row["status"], row["phase"]
    sample = dot.get("usage")
    wall, tokens = row["wall_us"], row["tokens"]
    if sample:
        if sample["calls"] != 1 or state == "queued" or status == "held":
            return "usage"
        full = sample["input_samples"] == sample["output_samples"] == 1
        known = (sample["input_tokens"] or 0) + (sample["output_tokens"] or 0)
        if status is None:
            wall, tokens = sample["wall_us"], known
            status = "measured" if full else "partial"
        elif (wall != sample["wall_us"] or (status == "measured") != full
              or (tokens != known if full else tokens < known)):
            return "usage"
    if phase in {"interrupted", "failed", "cancelled"}:
        # The ledger already checked this release against the original hold.
        if state != phase or status != "held":
            return "dispatch"
        group["released"] += 1
    elif status is None:
        group["unmeasured"] += 1
    elif status == "held":
        if ((phase == "pending" and not active) or (phase == "started" and state == "queued")
                or not 1 <= wall <= 120000000 or not 544 <= tokens <= 4608):
            return "dispatch"
        group["held"] += 1
        group["retained"] += int(not active)
        group["reserved_us"] += wall
        group["reserved_tokens"] += tokens
    else:
        if phase == "pending" or state == "queued":
            return "dispatch"
        group[status] += 1
        group["wall_us"] += wall
        if status == "measured":
            group["tokens"] += tokens
        elif row["status"] == "partial":
            group["reserved_tokens"] += tokens
    return None


def specialist_audit(project, rows, verified, admissions, accounting):
    """Bound the rollup by the admission cap, not by the 50 displayed executions."""
    def unavailable(reason):
        return {"issue": reason, "groups": []}

    if admissions is None or admissions["used"] > admissions["limit"]:
        return unavailable("admissions")
    if accounting.get("dot_budget", {}) is None:
        return unavailable("ledger")
    budget = accounting.get("dot_budget")
    if len(rows) != admissions["used"]:
        return unavailable("admissions")
    for row in rows:
        if ((budget is not None) != (row["status"] is not None)
                or row["project_id"] not in (None, project)):
            return unavailable("ledger")
        if row["task_id"] not in verified:
            return unavailable("binding")
        if row["phase"] is not None:
            if (budget is None or not isinstance(row["intent"], str)
                    or sha256(row["intent"].encode()).hexdigest() != row["binding_sha256"]):
                return unavailable("binding")
    groups = {}
    for row in rows:
        dot = verified[row["task_id"]]
        agent = dot["agent"]
        if agent not in groups:
            groups[agent] = _audit_group(agent)
        issue = _account(groups[agent], row, dot)
        if issue:
            return unavailable(issue)
    if budget is not None:
        def total(key):
            return sum(g[key] for g in groups.values())
        if any(total(k) != budget[k] for k in ("held", "partial", "released")):
            return unavailable("ledger")
        for key, reserved in (("wall_us", "reserved_us"), ("tokens", "reserved_tokens")):
            if key in budget and total(key) + total(reserved) != budget[key]["used"]:
                return unavailable("ledger")
    return {"issue": None, "groups": [groups[agent] for agent in sorted(groups)]}


@dataclass(frozen=True, slots=True, repr=False)
class EvidenceSnapshot:
    """Private to one authorized read. Includes untrusted inputs, never an API response."""
    state: dict
    formal_events: list[Row]
    admissions: dict | None
    rows: list[Row]
    visible: list[str]
    truncated: bool
    events: dict[str, list[Row]]
    annotations: dict[str, dict]
    ledger: LedgerTotals | dict

    @property
    def needs_token_profiles(self):
        if isinstance(self.ledger, LedgerTotals):
            return "dot_tokens" in self.state["plan"]
        return "tokens" in (self.ledger.get("dot_budget") or {})


def capture(db, state):
    """Exhaust all project queries in the caller's single read transaction."""
    project = state["id"]
    formal_events = db.execute("""
        SELECT id,task_key,action,timestamp FROM strategic_events
        WHERE project_id=? AND task_key IS NOT NULL
          AND action IN ('claimed','failed','retry_authorized','interrupted',
                         'agent_handoff','result_ready','accepted')
        ORDER BY id""", (project,)).fetchall()
    admissions = advisory_budget(db, project, state["plan"]["max_attempts"])
    rows, visible, truncated = _executions(db, project, admissions)
    events = _events(db, rows)
    # Keep measurements for the whole bounded rollup. Only visible executions
    # need reservation details. Neither is evidence until the binding checks pass.
    annotations = {row["task_id"]: {"execution_id": row["task_id"], "state": row["state"]}
                   for row in rows}
    attach_usage(db, annotations.values())
    if admissions and admissions["used"] > admissions["limit"]:
        # The diagnostic detail window cannot represent the entire ledger.
        details = [annotations[key] for key in visible if key in annotations]
        ledger = balances(db, project, state["plan"], admissions, details)
    else:
        ledger = read_totals(db, project, state["plan"], admissions)
        if isinstance(ledger, LedgerTotals) and (
                len(rows) != admissions["used"] or any(row["project_id"] != project for row in rows)):
            ledger = {"dot_budget": None}
    return EvidenceSnapshot(state, formal_events, admissions, rows, visible, truncated,
                            events, annotations, ledger)


def evidence(snapshot: EvidenceSnapshot):
    """Validate and hash the captured revision without opening another connection."""
    state = snapshot.state
    project = state["id"]
    current = checkpoint(state)
    tasks = {t["key"]: t for t in state["tasks"] if t["definition"]["kind"] == "agent"}
    formal_rows = {key: dict(formal(state, t), events=[]) for key, t in tasks.items()}
    for event in snapshot.formal_events:
        key = event["task_key"]
        if key in formal_rows:
            formal_rows[key]["events"].append({k: event[k] for k in ("id", "action", "timestamp")})
    for row in formal_rows.values():
        row["claims_match_attempts"] = sum(e["action"] == "claimed" for e in row["events"]) == row["attempts"]
    rows, visible = snapshot.rows, snapshot.visible
    admissions, accounting = snapshot.admissions, snapshot.ledger
    verified = {}
    for row in rows:
        try:
            binding = json.loads(row["intent"])
            if binding["project_ref"]["project_id"] != project:
                continue
            task_id = row["task_id"]
            dot = advisory(binding, row, tasks, current, snapshot.events.get(task_id, ()))
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            continue
        annotations = snapshot.annotations[task_id]
        for field in ("usage", "reservation_release", "reservation_retained"):
            if field in annotations:
                dot[field] = annotations[field]
        verified[task_id] = dot
    dots = [verified[key] for key in visible if key in verified]
    if isinstance(accounting, LedgerTotals):
        accounting = audit_balances(state["plan"], accounting, rows, snapshot.annotations, dots)
    invalid = len(visible) - len(dots)
    audit = specialist_audit(project, rows, verified, admissions, accounting)
    return {"project_id": state["id"], "checkpoint": current, "authorization_to_execute": False,
            "advisory_budget": admissions, "specialist_audit": audit, **accounting,
            "formal": list(formal_rows.values()), "advisory": dots,
            "invalid_bindings": invalid, "window_limited": snapshot.truncated}


_EXECUTIONS = """
    SELECT b.rowid AS position,b.task_id,b.review_id,b.intent,
           r.project_id,r.wall_us,r.tokens,r.status,d.phase,d.binding_sha256,
           CASE WHEN d.phase IN ('cancelled','failed','interrupted') THEN d.changed_at END AS changed_at,
           t.agent,t.goal,t.state,t.result
    FROM agent_dot_bindings b
    LEFT JOIN project_dot_reservations r USING(task_id)
    LEFT JOIN project_dot_dispatch d USING(task_id)
    LEFT JOIN agent_tasks t ON t.id=b.task_id
"""
_PROJECT_ROWS = _EXECUTIONS + f" WHERE {DOT_OWNER_SQL}=? ORDER BY b.rowid DESC LIMIT 61"


def _executions(db, project, admissions):
    # Keep the global detail window even when unrelated Dots hide this
    # project's entire history. Rowids may have gaps after deletions.
    if admissions is not None and admissions["used"] <= admissions["limit"]:
        edge = db.execute("SELECT rowid FROM agent_dot_bindings ORDER BY rowid DESC LIMIT 1 OFFSET 2000").fetchone()
        rows = db.execute(_PROJECT_ROWS, (project,)).fetchall()
        recent = [row["task_id"] for row in rows if edge is None or row["position"] > edge[0]]
        return rows, recent[:50], edge is not None or len(recent) > 50

    # Ownership is ambiguous or the cap was exceeded. Preserve the old bounded
    # detail reader for diagnosis, without computing a trusted rollup.
    visible = []
    truncated = False
    for index, row in enumerate(db.execute(
            "SELECT task_id,intent FROM agent_dot_bindings ORDER BY rowid DESC LIMIT 2001")):
        if index == 2000:
            truncated = True
            break
        try:
            if json.loads(row["intent"])["project_ref"]["project_id"] != project:
                continue
        except (ValueError, KeyError, TypeError, RecursionError):
            continue
        if len(visible) == 50:
            truncated = True
            break
        visible.append(row["task_id"])
    if not visible:
        return [], [], truncated
    params = ",".join("?" for _ in visible)
    rows = db.execute(_EXECUTIONS + f" WHERE b.task_id IN ({params})", visible).fetchall()
    return rows, visible, truncated


def _events(db, rows):
    events = defaultdict(list)
    if not rows:
        return events
    ids = [row["task_id"] for row in rows]
    params = ",".join("?" for _ in ids)
    # Filter by task only after fixing the global event retention boundary.
    for event in db.execute(f"""
        SELECT * FROM agent_execution_events
        WHERE task_id IN ({params}) AND id >= coalesce(
            (SELECT id FROM agent_execution_events ORDER BY id DESC LIMIT 1 OFFSET 1999),
            (SELECT min(id) FROM agent_execution_events))
        ORDER BY id""", ids):
        events[event["task_id"]].append(event)
    return events
