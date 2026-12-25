"""Resolve an explicitly selected saved preference; never auto-switch a schedule."""
from nexus.knowledge_embedding_settings import resolve


def prepare(store, guardian, revision, dimensions, scope, confirmed):
    if confirmed is not True:
        raise PermissionError("Explicit indexing confirmation required")
    if type(dimensions) is not int or not 1 <= dimensions <= 2048 or scope not in {"window", "chunks"}:
        raise ValueError("Invalid indexing selection")
    preference = resolve(store, guardian, revision, True)
    return {**preference, "dimensions": dimensions, "scope": scope,
            "preference_revision": revision}


def verify(store, guardian, config):
    """Reject stale selections before each batch; legacy pinned schedules unchanged."""
    if "preference_revision" not in config:
        return
    try:
        preference = resolve(store, guardian, config["preference_revision"], True)
    except ValueError as error:
        raise PermissionError("Saved embedding preference changed") from error
    if any(config.get(key) != value for key, value in preference.items()):
        raise PermissionError("Saved embedding identity changed")
