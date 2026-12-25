"""Finalize traversal progress, without inferring missing files."""
from .library_catalog_guardian import SCAN,PUBLISH,_authorize,_cancelled
from .library_catalog_queue import _active
from .library_catalog_progress import checkpoint
from .library_volume_handle import pin_volume,mount_id_matches
from pathlib import Path

def finalize_inventory(guardian,db,uuid,mountpoint,generation,*,cancelled):
    """Exclusive worker required; completion is not a filesystem snapshot."""
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    actions=(SCAN,PUBLISH)
    epoch=_authorize(guardian,actions)
    if _cancelled(guardian,epoch,cancelled):
        raise PermissionError("Finalization cancelled")
    with pin_volume(uuid,mountpoint) as fd:
        with guardian.authorized_publication(epoch,actions):
            db.execute("BEGIN IMMEDIATE")
            try:
                _active(db,uuid,generation)
                for table in ("catalog_pending","catalog_directories","catalog_directory_cursors"):
                    if db.execute(f"SELECT 1 FROM {table} WHERE volume_uuid=? AND generation=? LIMIT 1",(uuid,generation)).fetchone():
                        raise RuntimeError("Inventory work remains")
                if cancelled() or not mount_id_matches(fd,Path(mountpoint)):
                    raise RuntimeError("Finalization cancelled or mount changed")
                checkpoint(db,uuid,generation,status="complete")
                db.commit()
            except BaseException:
                db.rollback()
                raise
