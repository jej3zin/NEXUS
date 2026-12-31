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
