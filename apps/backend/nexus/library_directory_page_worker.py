"""Internal paged worker; exclusive worker ownership required."""
from .library_catalog_guardian import SCAN,PUBLISH,_authorize,_cancelled
from .library_catalog_queue import stage_entries
from .library_directory_queue import next_directory,advance_directory,_path
from .library_directory_cursor_store import read_cursor,save_cursor
from .library_directory_page import scan_page

def process_page(guardian,db,uuid,mountpoint,generation,*,cancelled,**budget):
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    actions=(SCAN,PUBLISH)
    epoch=_authorize(guardian,actions)
    with guardian.authorized_publication(epoch,actions):
        if cancelled():
            raise PermissionError("Page cancelled")
        path=next_directory(db,uuid,generation)
        if path is None:
            return None
        expected=read_cursor(db,uuid,generation,path)
    result=scan_page(uuid,mountpoint,path,expected,
        cancelled=lambda:_cancelled(guardian,epoch,cancelled),**budget)
    with guardian.authorized_publication(epoch,actions):
        if cancelled():
            raise PermissionError("Page cancelled")
        db.execute("BEGIN IMMEDIATE")
        try:
            if read_cursor(db,uuid,generation,path)!=expected:
                raise RuntimeError("Cursor changed")
            for offset in range(0,len(result.entries),256):
                if cancelled():
                    raise PermissionError("Page cancelled")
                stage_entries(db,uuid,generation,result.entries[offset:offset+256])
            if result.cursor is None:
                save_cursor(db,uuid,generation,path,expected,None)
                advance_directory(db,uuid,generation,path,result.children)
            else:
                prefix=path+b"/" if path else b""
                for child in result.children:
                    _path(child)
                    if not child.startswith(prefix) or not child[len(prefix):] or b"/" in child[len(prefix):]:
                        raise ValueError("Expected direct child")
                    db.execute("INSERT OR IGNORE INTO catalog_directories VALUES(?,?,?)",(uuid,generation,child))
                save_cursor(db,uuid,generation,path,expected,result.cursor)
            if cancelled():
                raise PermissionError("Page cancelled")
            db.commit()
        except BaseException:
            db.rollback()
            raise
    return result
