"""Explicit one-task Dot proposals from the existing project checkpoint.

The Dot produces a separate proposal. It never claims/completes a project
task, transfers permission, or writes a second project queue.
"""
import hmac
import re
from uuid import UUID


def validate_reference(value):
    if not isinstance(value, dict) or set(value) != {"project_id", "task_key", "checkpoint"}:
        raise ValueError("Invalid project Dot reference")
    ident, key, digest = (value[k] for k in ("project_id", "task_key", "checkpoint"))
    if (not isinstance(ident, str) or str(UUID(ident)) != ident
            or not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", key)
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("Invalid project Dot identity")


def proposal(state, task, sources):
    from nexus.projects import checkpoint
    definition = task["definition"]
    reference = {"project_id": state["id"], "task_key": task["key"], "checkpoint": checkpoint(state)}
    # Only the explicitly reviewed task contract and source identities. No
    # entire project objective, source excerpts, acceptance notes or memory.
    goal = (
        "Proposta consultiva para uma tarefa de projeto local. Não execute ações externas.\n"
        f"Projeto: {reference['project_id']} / tarefa: {reference['task_key']}\n"
        f"Título: {definition['title']}\n"
        f"Objetivo: {definition['arguments']['goal']}\n"
        f"Critério de aceite: {definition['acceptance']}\n"
        "Referências aceitas (identidades): " +
        (", ".join(f"{item['agent']}/{item['task_key']}" for item in sources) or "nenhuma")
    )
    if len(goal) > 4000:
        raise ValueError("Project Dot goal too long")
    return {"project_ref": reference, "agent": definition["arguments"]["role"], "goal": goal,
            "authorization_to_execute": False}


def resolve(db, reference):
    from nexus.projects import ProjectStore, checkpoint
    validate_reference(reference)
    state = ProjectStore.detail(db, reference["project_id"])
    if not hmac.compare_digest(checkpoint(state), reference["checkpoint"]):
        raise PermissionError("Project checkpoint changed")
    task = next((item for item in state["tasks"] if item["key"] == reference["task_key"]), None)
    if (task is None or task["definition"]["kind"] != "agent" or not task["ready"]
            or task["attempts"] >= 2 or state["attempts_used"] >= state["plan"]["max_attempts"]
            or db.execute("SELECT 1 FROM strategic_tasks WHERE state='running' LIMIT 1").fetchone()):
        raise PermissionError("Project task not available for review")
    try:
        sources = ProjectStore.checked_agent_inputs(state["id"], task, state["tasks"])
    except ValueError as error:
        raise PermissionError("Project sources invalid") from error
    return proposal(state, task, sources)


def require_intent(db, reference, agent, goal):
    try:
        observed = resolve(db, reference)
    except (KeyError, ValueError) as error:
        raise PermissionError("Project Dot intent unavailable") from error
    if observed["agent"] != agent or observed["goal"] != goal:
        raise PermissionError("Project Dot goal or role changed")
    return observed


def advisory_budget(db, project, limit):
    """Count committed admissions, including interruptions, outside the event/UI windows."""
    if type(limit) is not int or not 1 <= limit <= 60:
        return None
    # Unknown ownership cannot safely replenish the budget. Avoid exposing any
    # other project's records or interpreting a corrupt record as free capacity.
    used, unknown = db.execute("""
        SELECT count(*) FILTER (WHERE owner=?), count(*) FILTER (WHERE owner='')
        FROM (
            SELECT CASE WHEN NOT json_valid(intent) THEN ''
                        WHEN json_type(intent,'$.review_id') IS NOT 'text' THEN ''
                        WHEN json_type(intent,'$.project_ref') IS NULL THEN NULL
                        WHEN json_type(intent,'$.project_ref.project_id') IS NOT 'text' THEN ''
                        WHEN length(json_extract(intent,'$.project_ref.project_id')) != 36 THEN ''
                        ELSE json_extract(intent,'$.project_ref.project_id')
                   END AS owner
            FROM agent_dot_bindings
        )""", (project,)).fetchone()
    if unknown:
        return None
    return {"limit": limit, "used": used, "remaining": max(0, limit - used)}


def require_advisory_capacity(db, reference, profile):
    from nexus.agent_budget import BudgetConflict
    from nexus.projects import ProjectStore
    project = reference["project_id"]
    from nexus.project_dot_budget import reservation
    plan = ProjectStore.metadata(db, project)
    budget = advisory_budget(db, project, plan["max_attempts"])
    if budget is None or not budget["remaining"]:
        raise BudgetConflict("advisory", "Project advisory budget unavailable")
    return reservation(db, project, plan, budget, profile)
