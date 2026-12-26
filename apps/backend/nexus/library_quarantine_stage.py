"""Internal staging coordinator; orphan objects remain isolated on failure."""
from contextlib import contextmanager
from .library_catalog_guardian import _authorize, _cancelled
from .library_quarantine_guardian import STAGE
from .library_quarantine_storage import stage_copy
from .library_quarantine_store import register
from .library_quarantine_worker import worker_lease

def initialize_objects(db):
    if db.in_transaction or db.execute("PRAGMA user_version").fetchone()[0]!=1:
        raise RuntimeError("Expected initialized idle quarantine database")
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS quarantine_objects(
            item_id TEXT PRIMARY KEY, object_name TEXT NOT NULL UNIQUE
        ) WITHOUT ROWID""")

def guarded_stage_copy(guardian,db,source_fd,directory_fd,source_ref,*,max_bytes,reserve_bytes,cancelled,timeout_seconds=60):
    epoch=_authorize(guardian,(STAGE,))
    with worker_lease(directory_fd) as owned:
        return _stage_owned(guardian,db,source_fd,owned,source_ref,max_bytes=max_bytes,
            reserve_bytes=reserve_bytes,cancelled=cancelled,timeout_seconds=timeout_seconds,epoch=epoch)

def _stage_owned(guardian,db,source_fd,directory_fd,source_ref,*,max_bytes,reserve_bytes,cancelled,timeout_seconds,epoch,acquisition_link=None,expected=None,actions=(STAGE,)):
    if STAGE not in actions:
        raise PermissionError("Staging permission required")
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    def stop():
        return _cancelled(guardian,epoch,cancelled)
    @contextmanager
    def publication():
        with guardian.authorized_publication(epoch,actions):
            if stop():
                raise InterruptedError("Staging cancelled")
            yield
    name,digest,size=stage_copy(source_fd,directory_fd,max_bytes=max_bytes,
        reserve_bytes=reserve_bytes,cancelled=stop,publication=publication,
        timeout_seconds=timeout_seconds)
    if expected is not None and (digest,size)!=expected:
        raise RuntimeError("Acquisition staging digest or size mismatch")
    with publication():
        db.execute("BEGIN IMMEDIATE")
        try:
            item=register(db,digest,size,source_ref)
            db.execute("INSERT INTO quarantine_objects VALUES(?,?)",(item,name))
            if acquisition_link is not None:
                db.execute("INSERT INTO quarantine_acquisition_links VALUES(?,?,?)", (*acquisition_link,item))
            if stop():
                raise InterruptedError("Staging cancelled")
            db.commit()
        except BaseException:
            db.rollback()
            raise
    return item
