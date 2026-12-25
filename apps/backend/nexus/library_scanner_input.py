"""Read-only verified object access; does not mount or launch a scanner."""
import os
import re
import stat
from contextlib import contextmanager
from .library_hash import hash_descriptor

@contextmanager
def verified_input(directory_fd,name,*,sha256,size,cancelled,max_bytes,timeout_seconds=30):
    if not isinstance(name,str) or not re.fullmatch(r"[0-9a-f]{32}",name):
        raise ValueError("Invalid object name")
    if not isinstance(sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",sha256):
        raise ValueError("Invalid digest")
    if type(size) is not int or size<0 or type(max_bytes) is not int or not 0<=size<=max_bytes:
        raise ValueError("Invalid size budget")
    root=os.fstat(directory_fd)
    if not stat.S_ISDIR(root.st_mode) or root.st_uid!=os.getuid() or root.st_mode&0o077:
        raise PermissionError("Private directory required")
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=directory_fd)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_dev!=root.st_dev or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1 or info.st_size!=size:
            raise PermissionError("Invalid quarantine object")
        result=hash_descriptor(fd,cancelled=cancelled,max_bytes=max_bytes,timeout_seconds=timeout_seconds)
        if result.status!="complete" or result.sha256!=sha256 or result.size!=size or cancelled():
            raise RuntimeError("Quarantine object verification failed")
        yield fd
    finally:
        os.close(fd)
