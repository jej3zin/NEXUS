"""Internal copy primitive for a trusted, dedicated private directory."""
import hashlib
import os
import stat
import time
from uuid import uuid4

def _identity(s):
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

def stage_copy(source_fd, directory_fd, *, max_bytes, reserve_bytes, cancelled, publication, timeout_seconds=60):
    if type(max_bytes) is not int or max_bytes<0 or type(reserve_bytes) is not int or reserve_bytes<0:
        raise ValueError("Invalid capacity budget")
    if type(timeout_seconds) is not int or not 1<=timeout_seconds<=300:
        raise ValueError("Invalid timeout")
    root=os.fstat(directory_fd)
    if not stat.S_ISDIR(root.st_mode) or root.st_uid!=os.getuid() or root.st_mode&0o077:
        raise PermissionError("Private quarantine directory required")
    before=os.fstat(source_fd)
    if not stat.S_ISREG(before.st_mode) or before.st_size>max_bytes:
        raise ValueError("Unsupported source or size")
    capacity=os.fstatvfs(directory_fd)
    if capacity.f_bavail*capacity.f_frsize<before.st_size+reserve_bytes:
        raise OSError("Insufficient quarantine capacity")
    deadline=time.monotonic()+timeout_seconds
    def check():
        if cancelled() or time.monotonic()>=deadline:
            raise InterruptedError("Quarantine copy interrupted")
    name=uuid4().hex
    temporary="."+name+".partial"
    check()
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=directory_fd)
    try:
        digest=hashlib.sha256()
        offset=0
        while offset<before.st_size:
            check()
            data=os.pread(source_fd,min(1024*1024,before.st_size-offset),offset)
            if not data:
                raise OSError("Source shortened")
            digest.update(data)
            view=memoryview(data)
            while view:
                check()
                written=os.write(fd,view)
                if written<=0:
                    raise OSError("Incomplete write")
                view=view[written:]
            offset+=len(data)
        if os.pread(source_fd,1,offset) or _identity(os.fstat(source_fd))!=_identity(before):
            raise OSError("Source changed")
        os.fsync(fd)
        with publication():
            check()
            if _identity(os.fstat(source_fd))!=_identity(before):
                raise OSError("Source changed")
            os.link(temporary,name,src_dir_fd=directory_fd,dst_dir_fd=directory_fd,follow_symlinks=False)
            os.fsync(directory_fd)
        return name,digest.hexdigest(),offset
    finally:
        os.close(fd)
        os.unlink(temporary,dir_fd=directory_fd)
