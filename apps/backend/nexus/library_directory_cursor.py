"""Bounded-memory lexical pagination; not a filesystem snapshot."""
from dataclasses import dataclass
import heapq

@dataclass(frozen=True)
class DirectoryCursor:
    identity: tuple
    after: bytes | None = None

def select_page(names, identity, cursor, *, limit=256, cancelled):
    """Enumerate all names, retaining at most limit+1 smallest eligible names.

    Caller must verify directory identity before and after enumeration.
    A cancelled or incomplete enumeration must never advance the cursor.
    """
    if type(limit) is not int or not 1<=limit<=10000:
        raise ValueError("Invalid page limit")
    if not isinstance(cursor,DirectoryCursor) or cursor.identity!=identity:
        raise ValueError("Stale directory cursor")
    if cursor.after is not None and not isinstance(cursor.after,bytes):
        raise ValueError("Invalid cursor")
    def eligible():
        for name in names:
            if cancelled():
                raise InterruptedError("Directory enumeration cancelled")
            if not isinstance(name,bytes) or name in (b"",b".",b"..") or b"/" in name or b"\x00" in name:
                raise ValueError("Invalid directory entry")
            if cursor.after is None or name>cursor.after:
                yield name
    selected=heapq.nsmallest(limit+1,eligible())
    if cancelled():
        raise InterruptedError("Directory enumeration cancelled")
    page=tuple(selected[:limit])
    complete=len(selected)<=limit
    next_cursor=None if complete else DirectoryCursor(identity,page[-1])
    return page,next_cursor
