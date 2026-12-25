"""Internal transactional queue acknowledgement; trusted verified hashes only."""
from .library_catalog import record_observation
from .library_catalog_progress import checkpoint
from .library_catalog_queue import _active

def publish_queued_batch(db, uuid, generation, observations):
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    if type(observations) not in (tuple,list) or not 1 <= len(observations) <= 256:
        raise ValueError("Invalid batch")
    db.execute("BEGIN IMMEDIATE")
    try:
        _active(db,uuid,generation)
        for entry,digest in observations:
            if digest is None:
                raise ValueError("Verified digest required")
            cursor=db.execute("""DELETE FROM catalog_pending WHERE
                volume_uuid=? AND generation=? AND relative_path=? AND size=?
                AND mtime_ns=? AND inode=? AND ctime_ns=?""",
                (uuid,generation,entry.path,entry.size,entry.mtime_ns,entry.inode,entry.ctime_ns))
            if cursor.rowcount != 1:
                raise RuntimeError("Missing or changed queued entry")
            record_observation(db,uuid,entry,sha256=digest)
        checkpoint(db,uuid,generation)
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return len(observations)
