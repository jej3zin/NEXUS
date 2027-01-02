"""Review-only Dot handoff. Never enqueue, infer, grant authority or run skills."""
import asyncio
from hashlib import sha256
import re
from nexus.agent_budget import BudgetDenied, budget_timeout, cpu_capacity, reject_resource_fit
from nexus.model_router import identity, route, hardware_budget
from nexus.resources import admission_ram, snapshot, gpu_snapshot


async def preview(guardian, controls, catalog, provider, skills, root, *, agent, provider_name, model, skill, goal):
    if agent not in ("planner", "archivist", "reviewer") or provider_name not in ("ollama", "llamacpp", "localai"):
        raise ValueError("Unsupported Dot target")
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 4000:
        raise ValueError("Invalid goal")
    if not isinstance(model, str) or model.count("@") != 1:
        raise ValueError("Invalid identity")
    name, digest = model.split("@")
    if identity(name, digest) != model or name.casefold().endswith((":cloud", "-cloud")):
        raise ValueError("Invalid local identity")
    if skill is not None and (not isinstance(skill, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}@(100|[1-9][0-9]?)", skill)):
        raise ValueError("Invalid skill")
    actions = ("agents.read", "agents.run", "models.read", "resources.read", "chat.generate")
    if skill is not None:
        actions += ("skills.read", "skills.run")

    def current():
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise PermissionError("Revoked")
        for action in actions:
            guardian.require(action)
        ticket = controls.ticket(agent)
        observed = controls.profile(agent)
        if observed["revision"] != ticket:
            raise PermissionError("Specialist profile changed")
        profile = observed["profile"]
        if profile["model"] is not None and (provider_name != "ollama" or profile["model"] != name):
            raise PermissionError("Specialist model mismatch")
        rows = [row for row in catalog.list(guardian) if row["identity"] == model]
        if len(rows) != 1:
            raise ValueError("Exact reviewed model required")
        if skill is not None:
            slug, version = skill.split("@")
            if "skill_run" not in profile["tools"] or profile["max_tool_calls"] < 1:
                raise PermissionError("Skill outside specialist scope")
            if not any(row["slug"] == slug and row["version"] == int(version)
                       for row in skills.discover(guardian)):
                raise ValueError("Exact active skill unavailable")
        return observed, rows[0]

    with guardian.lock:
        epoch = guardian.epoch
        before = current()
    async with budget_timeout(asyncio.get_running_loop().time() + 10):
        installed = await provider.installed()
    with guardian.lock:
        observed, model_row = current()
        if (observed, model_row) != before:
            raise PermissionError("Review state changed")
        profile = observed["profile"]
        resources = snapshot(root)
        cpu_capacity(resources)
        ram = admission_ram(resources)
        if ram is None or ram["available"] < profile["minimum_available_ram_mib"] * 1024 * 1024:
            raise BudgetDenied("ram", "Insufficient specialist RAM")
        result = route([model_row["profile"]], installed, hardware_budget(resources, gpu_snapshot(), reserve_ram_mib=profile["minimum_available_ram_mib"]),
                         "planning", profile["context_tokens"], "balanced")
        selected = result["selected"]
        if selected is None or selected["identity"] != model:
            reject_resource_fit(result, "Exact model not admitted")
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise PermissionError("Revoked")
        return {
            "agent": agent, "provider": provider_name, "model": model, "skill": skill,
            "goal_sha256": sha256(goal.encode("utf-8")).hexdigest(),
            "agent_revision": observed["revision"], "model_revision": model_row["revision"],
            "guardian_epoch": epoch, "review_only": True, "authorization_to_execute": False,
            "queued": False, "inference_executed": False,
        }
