"""Advisory reconciliation only; requires exclusive cooperative worker ownership."""
import os
import re
import stat
from .library_catalog_guardian import _authorize, _cancelled
from .library_quarantine_worker import worker_lease

AUDIT="library.quarantine.audit"
_NAME=re.compile(r"[0-9a-f]{32}",re.ASCII)
_PARTIAL=re.compile(r"\.[0-9a-f]{32}\.partial",re.ASCII)

def reconcile(guardian,db,directory_fd,*,cancelled,limit=1000):
    if type(limit) is not int or not 1<=limit<=10000:
        raise ValueError("Invalid reconciliation limit")
    epoch=_authorize(guardian,(AUDIT,))
    with worker_lease(directory_fd) as owned:
        return _reconcile_owned(guardian,db,owned,cancelled=cancelled,limit=limit,epoch=epoch)

def _reconcile_owned(guardian,db,directory_fd,*,cancelled,limit,epoch):
    root=os.fstat(directory_fd)
    if not stat.S_ISDIR(root.st_mode) or root.st_uid!=os.getuid() or root.st_mode&0o077:
        raise PermissionError("Private quarantine directory required")
    def check():
        if _cancelled(guardian,epoch,cancelled):
            raise InterruptedError("Reconciliation cancelled")
    rows=db.execute("SELECT object_name FROM quarantine_objects LIMIT ?",(limit+1,)).fetchall()
    if len(rows)>limit:
        raise RuntimeError("Metadata limit exceeded")
    known={row[0] for row in rows}
    if any(not isinstance(n,str) or not _NAME.fullmatch(n) for n in known):
        raise RuntimeError("Invalid object metadata")
    seen=set()
    orphan=[]
    partial=[]
    unexpected=[]
    with os.scandir(directory_fd) as entries:
        for index,entry in enumerate(entries):
            check()
            if index>=limit:
                raise RuntimeError("Directory limit exceeded")
            name=entry.name
            info=entry.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_dev!=root.st_dev or info.st_nlink!=1:
                unexpected.append(name)
            elif _PARTIAL.fullmatch(name):
                partial.append(name)
            elif not _NAME.fullmatch(name):
                unexpected.append(name)
            elif name not in known:
                orphan.append(name)
            else:
                seen.add(name)
    with guardian.authorized_publication(epoch,(AUDIT,)):
        check()
        current=db.execute("SELECT object_name FROM quarantine_objects LIMIT ?",(limit+1,)).fetchall()
        if len(current)>limit or {row[0] for row in current}!=known:
            raise RuntimeError("Object mappings changed during reconciliation")
        after=os.fstat(directory_fd)
        if (root.st_mtime_ns,root.st_ctime_ns)!=(after.st_mtime_ns,after.st_ctime_ns):
            raise RuntimeError("Directory changed during reconciliation")
        return dict(orphan=sorted(orphan),partial=sorted(partial),
                    unexpected=sorted(unexpected),not_observed=sorted(known-seen))
