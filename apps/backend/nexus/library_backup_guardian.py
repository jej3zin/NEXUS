"""Internal backup authorization; paths must come from trusted configuration."""
from .library_catalog_backup import snapshot_catalog
from .library_catalog_guardian import _authorize, _cancelled

BACKUP = "library.catalog.backup"

def guarded_backup(guardian, source, destination, *, cancelled):
    """No default grants, arbitrary path endpoint, or overwrite."""
    actions = (BACKUP,)
    epoch = _authorize(guardian, actions)
    snapshot_catalog(source, destination,
        cancelled=lambda: _cancelled(guardian, epoch, cancelled),
        publication=lambda: guardian.authorized_publication(epoch, actions))
