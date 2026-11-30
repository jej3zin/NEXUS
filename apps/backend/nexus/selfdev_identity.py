"""Local account attribution for manual maintenance review, not human authentication."""
import os
import pwd
import stat
import sys


def maintenance_account(uid):
    """Verify the process and terminal belong to the configured non-root account."""
    if type(uid) is not int or uid <= 0 or os.getresuid() != (uid,) * 3:
        raise PermissionError("Maintenance account mismatch")
    try:
        account = pwd.getpwuid(uid)
        if account.pw_uid != uid or not account.pw_name:
            raise PermissionError("Maintenance account unavailable")
        descriptors = []
        for stream in (sys.stdin, sys.stdout):
            fd = stream.fileno()
            if not os.isatty(fd):
                raise PermissionError("Maintenance terminal required")
            info = os.fstat(fd)
            if (not stat.S_ISCHR(info.st_mode) or info.st_uid != uid
                    or info.st_mode & 0o022):
                raise PermissionError("Maintenance terminal ownership or permissions mismatch")
            descriptors.append(info.st_rdev)
        if descriptors[0] != descriptors[1]:
            raise PermissionError("Maintenance terminal mismatch")
    except (KeyError, OSError, ValueError) as exc:
        raise PermissionError("Maintenance account or terminal unavailable") from exc
    return account.pw_name
