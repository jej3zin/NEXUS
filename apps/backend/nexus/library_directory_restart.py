"""Restart traversal safely instead of trusting stale directory cursors."""
from .library_catalog_guardian import SCAN,PUBLISH,_authorize,_cancelled
from .library_catalog_progress import start_scan
from .library_catalog_queue import _active
from .library_directory_queue import seed_frontier
from .library_volume_handle import pin_volume

def restart_inventory(guardian,db,uuid,mountpoint,generation,*,cancelled):
    """Explicit restart; exclusive worker required. Existing catalog is retained."""
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    actions=(SCAN,PUBLISH)
    epoch=_authorize(guardian,actions)
    if _cancelled(guardian,epoch,cancelled):
        raise PermissionError("Restart cancelled")
    with pin_volume(uuid,mountpoint):
        with guardian.authorized_publication(epoch,actions):
            if cancelled():
                raise PermissionError("Restart cancelled")
            db.execute("BEGIN IMMEDIATE")
            try:
                _active(db,uuid,generation)
                new_generation=start_scan(db,uuid)
                seed_frontier(db,uuid,new_generation)
                if cancelled():
                    raise PermissionError("Restart cancelled")
                db.commit()
            except BaseException:
                db.rollback()
                raise
    return new_generation
