"""Recover queued work only; does not certify inventory completeness."""
from .library_catalog_guardian import SCAN, HASH, PUBLISH, _authorize, _cancelled
from .library_volume_handle import pin_volume
from .library_catalog_progress import _require

def recover_queue(guardian, db, uuid, mountpoint, generation, *, cancelled):
    """Trusted configuration and exclusive catalog worker ownership required."""
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    if type(generation) is not int or generation < 1:
        raise ValueError("Invalid generation")
    actions=(SCAN,HASH,PUBLISH)
    epoch=_authorize(guardian,actions)
    if _cancelled(guardian,epoch,cancelled):
        raise PermissionError("Recovery cancelled")
    with pin_volume(uuid,mountpoint):
        with guardian.authorized_publication(epoch,actions):
            if cancelled():
                raise PermissionError("Recovery cancelled")
            db.execute("BEGIN IMMEDIATE")
            try:
                _require(db,uuid)
                cursor=db.execute("""UPDATE catalog_scan_progress SET status='running'
                    WHERE volume_uuid=? AND generation=?
                    AND status IN ('interrupted','disconnected')""",(uuid,generation))
                if cursor.rowcount != 1:
                    raise RuntimeError("Generation is not recoverable")
                db.commit()
            except BaseException:
                db.rollback()
                raise
    return generation
