"""Read one directory without following symlinks or crossing mounts."""
from dataclasses import dataclass
import os
import stat
from pathlib import Path
from time import monotonic
from .library_directory_queue import _path
from .library_inventory import InventoryEntry, _mount_id
from .library_volume_handle import pin_volume, mount_id_matches

@dataclass(frozen=True)
class DirectoryResult:
    entries: tuple
    children: tuple
    complete: bool
    reason: str | None

def scan_directory(uuid,mountpoint,path,*,cancelled,max_entries=10000,timeout_seconds=30):
    _path(path)
    if type(max_entries) is not int or not 1<=max_entries<=10000 or type(timeout_seconds) is not int or not 1<=timeout_seconds<=60:
        raise ValueError("Invalid directory budget")
    deadline=monotonic()+timeout_seconds
    entries,children=[],[]
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    def stop():
        return cancelled() or monotonic()>=deadline
    def fail(reason):
        return DirectoryResult((),(),False,reason)
    try:
        if stop():
            return fail("cancelled_or_timeout")
        with pin_volume(uuid,mountpoint) as root:
            device=os.fstat(root).st_dev
            mount=_mount_id(root)
            fd=os.dup(root)
            try:
                for part in path.split(b"/") if path else ():
                    child=os.open(part,flags,dir_fd=fd)
                    os.close(fd)
                    fd=child
                    if os.fstat(fd).st_dev!=device or _mount_id(fd)!=mount:
                        return fail("foreign_mount")
                before=os.fstat(fd)
                with os.scandir(fd) as iterator:
                    for index,item in enumerate(iterator):
                        if stop():
                            return fail("cancelled_or_timeout")
                        if index>=max_entries:
                            return fail("entry_limit")
                        name=os.fsencode(item.name)
                        relative=path+b"/"+name if path else name
                        handle=os.open(name,os.O_PATH|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
                        try:
                            meta=os.fstat(handle)
                            if meta.st_dev!=device or _mount_id(handle)!=mount:
                                return fail("foreign_mount")
                            if stat.S_ISDIR(meta.st_mode):
                                _path(relative)
                                children.append(relative)
                            elif stat.S_ISREG(meta.st_mode):
                                entries.append(InventoryEntry(relative,meta.st_size,meta.st_mtime_ns,meta.st_ino,meta.st_ctime_ns))
                        finally:
                            os.close(handle)
                after=os.fstat(fd)
                current=os.stat(path or b".",dir_fd=root,follow_symlinks=False)
                identity=lambda s:(s.st_dev,s.st_ino,s.st_mtime_ns,s.st_ctime_ns)
                if identity(before)!=identity(after) or identity(after)!=identity(current):
                    return fail("directory_changed")
                if stop() or not mount_id_matches(root,Path(mountpoint)):
                    return fail("cancelled_or_mount_changed")
            finally:
                os.close(fd)
    except (OSError,RuntimeError,ValueError):
        return fail("unavailable")
    return DirectoryResult(tuple(entries),tuple(children),True,None)
