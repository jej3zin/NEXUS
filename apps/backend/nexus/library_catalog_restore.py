"""Recover a trusted catalog snapshot to a separate, unused application-state path.

Activation is intentionally separate. No replacement of a live database.
"""
from pathlib import Path
from .library_catalog_backup import snapshot_catalog
from .library_catalog_guardian import _authorize,_cancelled

RESTORE="library.catalog.restore"

def guarded_restore(guardian,source,destination,*,cancelled):
    """Trusted internal caller must validate both application-state paths."""
    actions=(RESTORE,)
    epoch=_authorize(guardian,actions)
    if _cancelled(guardian,epoch,cancelled):
        raise PermissionError("Catalog recovery cancelled")
    source=Path(source).resolve(strict=True)
    destination=Path(destination)
    if destination.resolve()==source:
        raise ValueError("Recovery requires a distinct destination")
    # Existing SQLite sidecars could contaminate a subsequently opened copy.
    import os
    for suffix in ("","-wal","-shm","-journal"):
        if os.path.lexists(str(destination)+suffix):
            raise FileExistsError(str(destination)+suffix)
    def publication():
        return guardian.authorized_publication(epoch,actions)
    snapshot_catalog(source,destination,
        cancelled=lambda:_cancelled(guardian,epoch,cancelled),
        publication=publication)
    return destination
