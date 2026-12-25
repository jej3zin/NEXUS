"""Use the native model router and managed inference lease for background refresh."""
from contextlib import nullcontext
from types import SimpleNamespace

import httpx

from nexus.inference_reservation import normal_inference
from nexus.managed_guardian import managed_identity
from nexus.model_router_api import local_provider, model_catalog
from nexus.routed_memory_vectors import refresh
from nexus.knowledge_chunk_service import refresh as refresh_chunks


async def run_refresh(app, config, epoch):
    state = app.state
    root = state.db.parent
    managed = managed_identity(root)
    if (managed.release_sha if managed else None) != state.release_sha:
        raise PermissionError("Managed inference identity changed")
    lease = normal_inference(root.parents[3]) if managed else nullcontext()
    request = SimpleNamespace(app=app)
    provider = config["provider"]
    from nexus.knowledge_index_selection import verify
    verify(state.advanced_memory, state.core.guardian, config)
    try:
        with lease:
            if config.get("scope") == "chunks":
                return await refresh_chunks(state.core.guardian, state.advanced_memory,
                                            model_catalog(request, provider), local_provider(request, provider, True),
                                            config["model"], config["digest"], config["context_tokens"],
                                            config["dimensions"], config["cursor"], 1, True, expected_epoch=epoch)
            return await refresh(state.core.guardian, state.advanced_memory,
                                 model_catalog(request, provider), local_provider(request, provider, True),
                                 config["model"], config["digest"], config["context_tokens"],
                                 config["dimensions"], 1, True, expected_epoch=epoch)
    except httpx.HTTPError as error:
        raise RuntimeError("Local embedding provider unavailable") from error
