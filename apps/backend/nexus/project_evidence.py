"""Read-only project evidence. Digests identify observations, never permissions."""
from collections import defaultdict
from hashlib import sha256
import json
from uuid import UUID

from nexus.dot_dispatch import validate_binding
from nexus.project_dot import advisory_budget
from nexus.agent_usage import attach_usage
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


def advisory(db, binding, row, tasks, current, history):
    validate_binding(binding)
    key = binding["project_ref"]["task_key"]
    task = tasks[key]
    ident = row["task_id"]
    if (str(UUID(ident)) != ident or binding["review_id"] != row["review_id"]
            or task["definition"]["arguments"]["role"] != binding["agent"]):
        raise ValueError("Inconsistent delegation")
    record = db.execute("SELECT agent,goal,state,result FROM agent_tasks WHERE id=?", (ident,)).fetchone()
    if (not record or record["agent"] != binding["agent"]
            or sha256(record["goal"].encode()).hexdigest() != binding["goal_sha256"]):
        raise ValueError("Inconsistent queue entry")
    status, result = record["state"], record["result"]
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
        # balances() already checked the release against the original hold.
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


def specialist_audit(db, project, tasks, current, events, admissions, accounting):
    """Bound the rollup by the admission cap, not by the 50 displayed executions."""
    def unavailable(reason):
        return {"issue": reason, "groups": []}

    if admissions is None or admissions["used"] > admissions["limit"]:
        return unavailable("admissions")
    if accounting.get("dot_budget", {}) is None:
        return unavailable("ledger")
    budget = accounting.get("dot_budget")
    rows = db.execute("""
        SELECT b.task_id,b.review_id,b.intent,r.project_id,r.wall_us,r.tokens,r.status,
               d.phase,d.binding_sha256
        FROM agent_dot_bindings b
        LEFT JOIN project_dot_reservations r USING(task_id)
        LEFT JOIN project_dot_dispatch d USING(task_id)
        WHERE CASE WHEN json_valid(b.intent)
                   THEN json_extract(b.intent,'$.project_ref.project_id')=? END
        ORDER BY b.rowid DESC LIMIT 61""", (project,)).fetchall()
    if len(rows) != admissions["used"]:
        return unavailable("admissions")
    verified = []
    for row in rows:
        if ((budget is not None) != (row["status"] is not None)
                or row["project_id"] not in (None, project)):
            return unavailable("ledger")
        try:
            binding = json.loads(row["intent"])
            if (binding["project_ref"]["project_id"] != project or
                    (row["phase"] is not None and (budget is None or
                     sha256(row["intent"].encode()).hexdigest() != row["binding_sha256"]))):
                return unavailable("binding")
            verified.append(advisory(db, binding, row, tasks, current, events[row["task_id"]][::-1]))
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            return unavailable("binding")
    attach_usage(db, verified)
    groups = {}
    for row, dot in zip(rows, verified):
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


def evidence(db, state):
    current = checkpoint(state)
    tasks = {t["key"]: t for t in state["tasks"] if t["definition"]["kind"] == "agent"}
    formal_rows = {key: dict(formal(state, t), events=[]) for key, t in tasks.items()}
    for event in db.execute("""SELECT id,task_key,action,timestamp FROM strategic_events
                               WHERE project_id=? ORDER BY id""", (state["id"],)):
        key = event["task_key"]
        if key in formal_rows and event["action"] in {
                "claimed", "failed", "retry_authorized", "interrupted",
                "agent_handoff", "result_ready", "accepted"}:
            formal_rows[key]["events"].append({k: event[k] for k in ("id", "action", "timestamp")})
    for row in formal_rows.values():
        row["claims_match_attempts"] = sum(e["action"] == "claimed" for e in row["events"]) == row["attempts"]
    events = defaultdict(list)
    for event in db.execute("SELECT * FROM agent_execution_events ORDER BY id DESC LIMIT 2000"):
        events[event["task_id"]].append(event)
    dots = []
    invalid = 0
    # Bound work independently of queue lifetime, including unrelated Dots.
    rows = db.execute("SELECT task_id,review_id,intent FROM agent_dot_bindings ORDER BY rowid DESC LIMIT 2001")
    truncated = False
    for index, row in enumerate(rows):
        if index == 2000:
            truncated = True
            break
        try:
            binding = json.loads(row["intent"])
        except (ValueError, TypeError, RecursionError):
            continue  # Cannot safely attribute this record to any project.
        ref = binding.get("project_ref") if isinstance(binding, dict) else None
        if not isinstance(ref, dict) or ref.get("project_id") != state["id"]:
            continue
        if len(dots) + invalid >= 50:
            truncated = True
            break
        try:
            history = events[row["task_id"]][::-1]
            dots.append(advisory(db, binding, row, tasks, current, history))
        except (KeyError, TypeError, ValueError, AttributeError):
            invalid += 1
    from nexus.project_dot_budget import balances
    attach_usage(db, dots)
    admissions = advisory_budget(db, state["id"], state["plan"]["max_attempts"])
    accounting = balances(db, state["id"], state["plan"], admissions, dots)
    audit = specialist_audit(db, state["id"], tasks, current, events, admissions, accounting)
    return {"project_id": state["id"], "checkpoint": current, "authorization_to_execute": False,
            "advisory_budget": admissions, "specialist_audit": audit, **accounting,
            "formal": list(formal_rows.values()), "advisory": dots,
            "invalid_bindings": invalid, "window_limited": truncated}
