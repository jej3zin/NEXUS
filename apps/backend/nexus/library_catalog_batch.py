"""Internal transactional batch publication; caller must enforce Guardian."""
from .library_catalog import record_observation
from .library_catalog_progress import checkpoint

MAX_BATCH = 256

def publish_batch(db, uuid, generation, observations):
    """Accept bounded tuples of (InventoryEntry, verified digest or None).

    Caller owns source verification and authorization. No missing-file inference.
    """
    if db.in_transaction:
        raise RuntimeError("Dedicated batch transaction required")
    if type(observations) not in (tuple, list) or not 1 <= len(observations) <= MAX_BATCH:
        raise ValueError("Invalid batch size")
    batch = tuple(observations)
    with db:
        db.execute("BEGIN IMMEDIATE")
        checkpoint(db, uuid, generation)
        for entry, digest in batch:
            record_observation(db, uuid, entry, sha256=digest)
    return len(batch)
