import os
import stat
import re

def read_token(root, item):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}",item):
        raise ValueError("Invalid integration id")
    fd=os.open(root / ("integration-"+item+".token"),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as handle:
        meta=os.fstat(handle.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_uid!=os.getuid() or meta.st_mode & 0o077:
            raise PermissionError("Unsafe credential")
        # Permit one final CRLF for credentials written by text editors.
        raw = handle.read(4099)
        if len(raw) > 4098:
            raise ValueError("Invalid credential")
        value = raw.strip()
    if not value or len(value)>4096 or any(b<33 or b>126 for b in value):
        raise ValueError("Invalid credential")
    return value.decode("ascii")
