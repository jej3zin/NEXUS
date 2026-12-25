"""Advisory availability classification; never infer file absence from scan progress."""
from dataclasses import dataclass
from .library_volumes import inspect_volume
from .library_catalog_progress import read_progress
from .library_catalog_guardian import SCAN,_authorize,_cancelled

@dataclass(frozen=True)
class Availability:
    volume_status: str
    scan_status: str
    location_status: str

def guarded_availability(guardian,db,uuid,mountpoint,*,cancelled):
    actions=(SCAN,)
    epoch=_authorize(guardian,actions)
    if _cancelled(guardian,epoch,cancelled):
        raise PermissionError("Availability check cancelled")
    observation=inspect_volume(uuid,mountpoint)
    with guardian.authorized_publication(epoch,actions):
        if cancelled():
            raise PermissionError("Availability check cancelled")
        progress=read_progress(db,uuid)
        scan_status="not_started" if progress is None else progress[1]
        status=observation.status
        if status=="disconnected":
            location="volume_disconnected"
        elif status!="available":
            location="volume_unavailable"
        else:
            location="unverified"
        return Availability(status,scan_status,location)
