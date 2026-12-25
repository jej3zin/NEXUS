"""Immutable bounded input for a trusted local scanner; no process execution."""
import os
import fcntl
import hashlib
from contextlib import contextmanager
from time import monotonic

@contextmanager
def sealed_snapshot(source_fd, *, sha256, size, max_bytes, cancelled, timeout_seconds=30):
    if type(size) is not int or type(max_bytes) is not int or not 0 <= size <= max_bytes <= 64*1024*1024:
        raise ValueError("Invalid snapshot budget")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120:
        raise ValueError("Invalid timeout")
    deadline=monotonic()+timeout_seconds
    def check():
        if cancelled() or monotonic() >= deadline:
            raise InterruptedError("Snapshot interrupted")
    check()
    fd=os.memfd_create("nexus-scanner",os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
    try:
        digest=hashlib.sha256()
        offset=0
        while offset<size:
            check()
            chunk=os.pread(source_fd,min(1024*1024,size-offset),offset)
            if not chunk:
                raise RuntimeError("Truncated input")
            digest.update(chunk)
            view=memoryview(chunk)
            while view:
                check()
                written=os.write(fd,view)
                if written<=0:
                    raise RuntimeError("Snapshot write failed")
                view=view[written:]
            offset+=len(chunk)
        check()
        if os.pread(source_fd,1,size) or digest.hexdigest()!=sha256:
            raise RuntimeError("Snapshot identity mismatch")
        seals=fcntl.F_SEAL_WRITE|fcntl.F_SEAL_GROW|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_SEAL
        fcntl.fcntl(fd,fcntl.F_ADD_SEALS,seals)
        if fcntl.fcntl(fd,fcntl.F_GET_SEALS)&seals!=seals:
            raise RuntimeError("Snapshot not sealed")
        os.lseek(fd,0,os.SEEK_SET)
        check()
        yield fd
    finally:
        os.close(fd)
