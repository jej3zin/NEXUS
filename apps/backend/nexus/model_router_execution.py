"""Local planning admission. Never install, switch mid-plan or use remote providers."""
from nexus.agent_budget import reject_resource_fit
from nexus.model_providers import OllamaCatalog
from nexus.model_router import hardware_budget, identity, route
from nexus.resources import snapshot, gpu_snapshot


async def planning_selection(guardian, catalog, root, epoch, action, pinned=None, provider=None, context_tokens=4096, reserve_ram_mib=512):
    """Choose the best reviewed planning profile or revalidate an existing identity.

    Caller holds the shared generation semaphore. A pinned identity must still
    be admitted; a change in rank alone does not invalidate an in-flight plan.
    """
    if catalog is None:
        raise ValueError("Reviewed model catalog required")

    def authorize():
        if guardian.epoch != epoch:
            raise PermissionError("Routing revoked")
        for permission in (action, "models.read", "resources.read", "chat.generate"):
            guardian.require(permission)

    with guardian.lock:
        authorize()
    installed = await (provider if provider is not None else OllamaCatalog()).installed()
    with guardian.lock:
        authorize()
        profiles = [row["profile"] for row in catalog.list(guardian)]
        if pinned is not None:
            profiles = [p for p in profiles if identity(p["name"], p["digest"]) == pinned]
        budget = hardware_budget(snapshot(root), gpu_snapshot(), reserve_ram_mib=reserve_ram_mib)
        result = route(profiles, installed, budget, "planning", context_tokens, "balanced")
        if result["selected"] is None:
            reject_resource_fit(result, "No admitted reviewed planning model")
        return result["selected"]
