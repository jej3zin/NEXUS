"""Internal bounded directory worker; exclusive catalog worker ownership required."""
from .library_catalog_guardian import SCAN,PUBLISH,_authorize,_cancelled
from .library_catalog_queue import stage_entries
from .library_directory_queue import next_directory,advance_directory
from .library_directory_scan import scan_directory

def process_directory(guardian,db,uuid,mountpoint,generation,*,cancelled,**budget):
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    actions=(SCAN,PUBLISH)
    epoch=_authorize(guardian,actions)
    with guardian.authorized_publication(epoch,actions):
        if cancelled():
            raise PermissionError("Directory processing cancelled")
        path=next_directory(db,uuid,generation)
    if path is None:
        return None
    result=scan_directory(uuid,mountpoint,path,
        cancelled=lambda:_cancelled(guardian,epoch,cancelled),**budget)
    with guardian.authorized_publication(epoch,actions):
        if cancelled():
            raise PermissionError("Directory processing cancelled")
        if not result.complete:
            return result
        db.execute("BEGIN IMMEDIATE")
        try:
            for offset in range(0,len(result.entries),256):
                if cancelled():
                    raise PermissionError("Directory staging cancelled")
                stage_entries(db,uuid,generation,result.entries[offset:offset+256])
            advance_directory(db,uuid,generation,path,result.children)
            if cancelled():
                raise PermissionError("Directory staging cancelled")
            db.commit()
        except BaseException:
            db.rollback()
            raise
    return result
