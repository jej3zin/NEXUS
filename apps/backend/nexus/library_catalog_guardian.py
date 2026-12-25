"""Internal Guardian gates; no default grants or public endpoints."""
from time import monotonic
from .library_inventory import scan_volume
from .library_verified_hash import verified_hash
from .library_catalog_batch import publish_batch
from .library_catalog_queue import stage_entries, pending_entries
from .library_catalog_queue_batch import publish_queued_batch

SCAN = "library.catalog.scan"
HASH = "library.catalog.hash"
PUBLISH = "library.catalog.publish"

def _authorize(guardian, actions):
    with guardian.lock:
        epoch = guardian.epoch
        for action in actions:
            guardian.require(action)
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise PermissionError("Library authorization revoked")
        return epoch

def _cancelled(guardian, epoch, cancelled):
    if cancelled():
        return True
    with guardian.lock:
        return guardian.epoch != epoch or guardian.status()["stopped"]

def guarded_scan(guardian, uuid, mountpoint, *, cancelled, **budget):
    epoch = _authorize(guardian, (SCAN,))
    result = scan_volume(uuid, mountpoint,
        cancelled=lambda: _cancelled(guardian, epoch, cancelled), **budget)
    with guardian.authorized_publication(epoch, (SCAN,)):
        return result

def guarded_hash_batch(guardian, db, uuid, mountpoint, generation, entries, *,
                       cancelled, max_bytes, timeout_seconds=30, batch_timeout_seconds=60, queued=False):
    """Publish only freshly verified hashes, in one bounded transaction.

    UUID, mountpoint, DB and generation must be trusted operator configuration.
    No caller-supplied digests are accepted.
    """
    if type(queued) is not bool:
        raise ValueError("Invalid queue option")
    if type(entries) not in (tuple, list) or not 1 <= len(entries) <= 256:
        raise ValueError("Invalid batch size")
    if type(max_bytes) is not int or not 0 <= max_bytes <= 2**63 - 1:
        raise ValueError("Invalid byte budget")
    if type(batch_timeout_seconds) is not int or not 1 <= batch_timeout_seconds <= 300:
        raise ValueError("Invalid batch timeout")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 300:
        raise ValueError("Invalid file timeout")
    deadline = monotonic() + batch_timeout_seconds
    def stop():
        return cancelled() or monotonic() >= deadline
    actions = (SCAN, HASH, PUBLISH)
    epoch = _authorize(guardian, actions)
    observations = []
    remaining = max_bytes
    for entry in tuple(entries):
        if _cancelled(guardian, epoch, stop):
            raise PermissionError("Library operation cancelled or revoked")
        result = verified_hash(uuid, mountpoint, entry,
            cancelled=lambda: _cancelled(guardian, epoch, stop),
            max_bytes=remaining, timeout_seconds=timeout_seconds)
        if result.status != "complete" or result.size != entry.size:
            raise RuntimeError("Source hash not verified")
        remaining -= result.size
        observations.append((entry, result.sha256))
    with guardian.authorized_publication(epoch, actions):
        if stop():
            raise PermissionError("Library operation cancelled or timed out")
        publisher = publish_queued_batch if queued else publish_batch
        return publisher(db, uuid, generation, observations)

def guarded_stage(guardian, db, uuid, generation, entries, *, cancelled):
    actions = (SCAN, PUBLISH)
    epoch = _authorize(guardian, actions)
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    with guardian.authorized_publication(epoch, actions):
        if cancelled():
            raise PermissionError("Queue staging cancelled")
        db.execute("BEGIN IMMEDIATE")
        try:
            stage_entries(db, uuid, generation, entries)
            db.commit()
        except BaseException:
            db.rollback()
            raise

def guarded_process_pending(guardian, db, uuid, mountpoint, generation, *,
                            cancelled, limit=256, **budget):
    actions = (SCAN, HASH, PUBLISH)
    epoch = _authorize(guardian, actions)
    with guardian.authorized_publication(epoch, actions):
        if cancelled():
            raise PermissionError("Queue processing cancelled")
        entries = pending_entries(db, uuid, generation, limit=limit)
    if not entries:
        return 0
    return guarded_hash_batch(guardian, db, uuid, mountpoint, generation, entries,
        cancelled=lambda: _cancelled(guardian, epoch, cancelled), queued=True, **budget)
