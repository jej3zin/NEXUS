"""Strict bounded local diagnostic evidence; no execution or authority."""
import json
import os
import stat


def read_private(fd, name, maximum):
    handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(handle, "rb") as stream:
        before = os.fstat(stream.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                or before.st_nlink != 1 or before.st_mode & 0o077):
            raise PermissionError("Unsafe diagnostic evidence")
        if before.st_size > maximum:
            raise ValueError("Diagnostic evidence exceeds size limit")
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
        current = os.stat(name, dir_fd=fd, follow_symlinks=False)
        def identity(meta):
            return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_nlink,
                    meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns)
        if len(raw) != before.st_size or len(raw) > maximum or identity(before) != identity(after) or identity(after) != identity(current):
            raise ValueError("Diagnostic evidence changed")
        return raw


def parse_history(raw):
    # Both history formats contain only integers, strings, null, arrays
    # and objects. Reject floating values and ambiguous object members.
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate diagnostic field")
            result[key] = value
        return result

    def invalid(_):
        raise ValueError("Unexpected diagnostic number")

    try:
        source = raw.decode("utf-8")
        depth = 0
        quoted = escaped = False
        for char in source:
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
            elif char == '"':
                quoted = True
            elif char in "[{":
                depth += 1
                if depth > 8:
                    raise ValueError("Diagnostic nesting exceeds limit")
            elif char in "]}":
                depth -= 1
                if depth < 0:
                    raise ValueError("Invalid diagnostic nesting")
        return json.loads(source, object_pairs_hook=unique,
                          parse_constant=invalid, parse_float=invalid)
    except (ValueError, RecursionError) as error:
        raise ValueError("Invalid diagnostic history JSON") from error
