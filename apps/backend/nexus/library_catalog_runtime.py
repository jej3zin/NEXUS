"""Internal catalog orchestration; trusted paths and exclusive worker required."""
from .library_catalog import initialize
from .library_catalog_progress import initialize_progress,start_scan,read_progress
from .library_catalog_queue import initialize_queue
from .library_directory_queue import initialize_frontier,seed_frontier
from .library_directory_cursor_store import initialize_cursors
from .library_directory_page_worker import process_page
from .library_catalog_guardian import SCAN,PUBLISH,_authorize,_cancelled,guarded_process_pending
from .library_catalog_finalize import finalize_inventory
from .library_volume_handle import pin_volume

def initialize_runtime(db):
    initialize(db)
    initialize_progress(db)
    initialize_queue(db)
    initialize_frontier(db)
    initialize_cursors(db)

def begin_inventory(guardian,db,uuid,mountpoint,*,cancelled):
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    actions=(SCAN,PUBLISH)
    epoch=_authorize(guardian,actions)
    if _cancelled(guardian,epoch,cancelled):
        raise PermissionError("Inventory cancelled")
    with pin_volume(uuid,mountpoint):
        with guardian.authorized_publication(epoch,actions):
            db.execute("BEGIN IMMEDIATE")
            try:
                prior=read_progress(db,uuid)
                if prior is not None and prior[1] in ("running","interrupted","disconnected"):
                    raise RuntimeError("Existing generation requires explicit recovery or restart")
                generation=start_scan(db,uuid)
                seed_frontier(db,uuid,generation)
                if cancelled():
                    raise PermissionError("Inventory cancelled")
                db.commit()
            except BaseException:
                db.rollback()
                raise
    return generation

def inventory_step(guardian,db,uuid,mountpoint,generation,*,cancelled,max_bytes,page_limit=256):
    """One bounded step; no automatic retries, scheduling or permission grants."""
    page=process_page(guardian,db,uuid,mountpoint,generation,cancelled=cancelled,limit=page_limit)
    if page is not None:
        return "directory_page"
    result=guarded_process_pending(guardian,db,uuid,mountpoint,generation,cancelled=cancelled,max_bytes=max_bytes)
    # The pending worker's return value is not a completion proof.
    # Finalization independently verifies all queues.
    if result:
        return "hash_batch"
    finalize_inventory(guardian,db,uuid,mountpoint,generation,cancelled=cancelled)
    return "complete"
