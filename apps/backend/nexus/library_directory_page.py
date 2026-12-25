"""Paged inventory of a stable directory; no source writes."""
from dataclasses import dataclass
import os
import stat
from pathlib import Path
from time import monotonic
from .library_directory_queue import _path
from .library_directory_cursor import DirectoryCursor,select_page
from .library_inventory import InventoryEntry,_mount_id
from .library_volume_handle import pin_volume,mount_id_matches

@dataclass(frozen=True)
class PageResult:
    entries: tuple
    children: tuple
    cursor: DirectoryCursor | None

def scan_page(uuid,mountpoint,path,cursor,*,cancelled,limit=256,timeout_seconds=60):
    _path(path)
    if type(timeout_seconds) is not int or not 1<=timeout_seconds<=300:
        raise ValueError("Invalid timeout")
    deadline=monotonic()+timeout_seconds
    def stop():
        return cancelled() or monotonic()>=deadline
    def check():
        if stop():
            raise InterruptedError("Directory page cancelled")
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    def descend(root,device,mount):
        fd=os.dup(root)
        try:
            for part in path.split(b"/") if path else ():
                check()
                child=os.open(part,flags,dir_fd=fd)
                os.close(fd)
                fd=child
                if os.fstat(fd).st_dev!=device or _mount_id(fd)!=mount:
                    raise RuntimeError("Foreign mount")
            return fd
        except BaseException:
            os.close(fd)
            raise
    def identity(fd):
        s=os.fstat(fd)
        return (s.st_dev,s.st_ino,s.st_mtime_ns,s.st_ctime_ns,_mount_id(fd))
    check()
    with pin_volume(uuid,mountpoint) as root:
        device=os.fstat(root).st_dev
        mount=_mount_id(root)
        fd=descend(root,device,mount)
        try:
            before=identity(fd)
            with os.scandir(fd) as iterator:
                names,next_cursor=select_page((os.fsencode(e.name) for e in iterator),before,
                    cursor if cursor is not None else DirectoryCursor(before),limit=limit,cancelled=stop)
            entries,children=[],[]
            for name in names:
                check()
                relative=path+b"/"+name if path else name
                handle=os.open(name,os.O_PATH|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
                try:
                    meta=os.fstat(handle)
                    if meta.st_dev!=device or _mount_id(handle)!=mount:
                        raise RuntimeError("Foreign mount")
                    if stat.S_ISDIR(meta.st_mode):
                        _path(relative)
                        children.append(relative)
                    elif stat.S_ISREG(meta.st_mode):
                        entries.append(InventoryEntry(relative,meta.st_size,meta.st_mtime_ns,meta.st_ino,meta.st_ctime_ns))
                finally:
                    os.close(handle)
            current=descend(root,device,mount)
            try:
                if before!=identity(fd) or before!=identity(current) or not mount_id_matches(root,Path(mountpoint)):
                    raise RuntimeError("Directory or mount changed")
            finally:
                os.close(current)
            check()
            return PageResult(tuple(entries),tuple(children),next_cursor)
        finally:
            os.close(fd)
