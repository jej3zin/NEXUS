"""Advisory restart planning; never treats metadata as verified content."""
from dataclasses import dataclass
import re

@dataclass(frozen=True)
class ResumePlan:
    previously_observed: tuple
    requires_hash: tuple

def plan_resume(db, uuid, entries, *, limit=256, force_rehash=False):
    """Classify a fresh inventory batch using persistent observations.

    No filesystem access, publication, deletion, or missing-file inference.
    Previously observed entries are hints only, not proof of current content.
    """
    if not isinstance(uuid, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,127}", uuid):
        raise ValueError("Invalid UUID")
    if type(limit) is not int or not 1 <= limit <= 256:
        raise ValueError("Invalid resume limit")
    if type(force_rehash) is not bool:
        raise ValueError("Invalid rehash option")
    if type(entries) not in (tuple, list) or len(entries) > limit:
        raise ValueError("Invalid inventory batch")
    observed, pending = [], []
    for entry in tuple(entries):
        row = db.execute("""SELECT size, mtime_ns, ctime_ns, inode, sha256
            FROM catalog_locations WHERE volume_uuid=? AND relative_path=?""",
            (uuid, entry.path)).fetchone()
        if (not force_rehash and row is not None
                and tuple(row[:4]) == (entry.size, entry.mtime_ns, entry.ctime_ns, entry.inode)
                and isinstance(row[4], str) and re.fullmatch(r"[0-9a-f]{64}", row[4])):
            observed.append(entry)
        else:
            pending.append(entry)
    return ResumePlan(tuple(observed), tuple(pending))
