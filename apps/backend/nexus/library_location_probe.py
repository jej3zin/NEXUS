"""Advisory per-location metadata probe; no source writes."""
import os
import stat
from pathlib import Path
from .library_volume_handle import pin_volume,mount_id_matches
from .library_inventory import _mount_id
from .library_catalog_guardian import SCAN,_authorize,_cancelled

def probe_location(guardian,uuid,mountpoint,path,*,cancelled):
    if type(path) is not bytes or not path or b"\x00" in path:
        raise ValueError("Invalid path")
    parts=path.split(b"/")
    if len(parts)>33 or any(p in (b"",b".",b"..") for p in parts):
        raise ValueError("Invalid path")
    actions=(SCAN,)
    epoch=_authorize(guardian,actions)
    def check():
        if _cancelled(guardian,epoch,cancelled):
            raise PermissionError("Location probe cancelled")
    check()
    with pin_volume(uuid,mountpoint) as root:
        device=os.fstat(root).st_dev
        mount=_mount_id(root)
        fd=os.dup(root)
        try:
            result="unverified"
            for i,part in enumerate(parts):
                check()
                try:
                    child=os.open(part,os.O_PATH|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
                except FileNotFoundError:
                    result="not_observed"
                    break
                os.close(fd)
                fd=child
                info=os.fstat(fd)
                if info.st_dev!=device or _mount_id(fd)!=mount:
                    result="foreign_mount"
                    break
                if i==len(parts)-1:
                    result="present" if stat.S_ISREG(info.st_mode) else "not_regular"
                elif not stat.S_ISDIR(info.st_mode):
                    result="blocked_path"
                    break
            with guardian.authorized_publication(epoch,actions):
                if cancelled() or not mount_id_matches(root,Path(mountpoint)):
                    raise RuntimeError("Location observation invalidated")
                return result
        finally:
            os.close(fd)
