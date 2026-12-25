"""Incremental refresh of the existing bounded routed memory vector cache."""
from contextlib import closing
from hashlib import sha256
import json

ACTIONS = ("memory.read", "memory.write", "models.read", "models.embed", "resources.read")


def _digest(content):
    return sha256(content.encode("utf-8")).hexdigest()


def _cached(db, key, window):
    rows = db.execute("SELECT memory_id,digest,vector FROM routed_memory_vectors "
                      "WHERE space=? ORDER BY memory_id LIMIT ?", (key, window + 1)).fetchall()
    if len(rows) > window:
        raise ValueError("Oversized vector cache; rebuild explicitly")
    return {row[0]: (row[1], row[2]) for row in rows}


def _valid(rows, cached, normalize, dimensions):
    valid = set()
    for row in rows:
        entry = cached.get(row["id"])
        if entry is None or entry[0] != _digest(row["content"]):
            continue
        try:
            if len(normalize(json.loads(entry[1]))) == dimensions:
                valid.add(row["id"])
        except (ValueError, TypeError, OverflowError):
            continue
    return valid


async def refresh_window(g, store, vector, space, check, admit, *, snapshot,
                         normalize, dimensions, batch_size, window, prefix, max_spaces):
    """Refresh a small batch; preserve other spaces and reject stale publication."""
    if type(dimensions) is not int or not 1 <= dimensions <= 2048:
        raise ValueError("Invalid embedding dimensions")
    if type(batch_size) is not int or not 1 <= batch_size <= 8:
        raise ValueError("Invalid embedding batch size")
    key = space(dimensions)
    with g.lock:
        check()
        epoch = g.epoch
        with closing(store.connect()) as db:
            rows = snapshot(store, db)
            cached = _cached(db, key, window)
    valid = _valid(rows, cached, normalize, dimensions)
    missing = [r for r in rows if r["id"] not in valid]
    fresh = []
    for row in missing[:batch_size]:
        check()
        value = await vector(row["content"][:prefix])
        if len(value) != dimensions:
            raise ValueError("Embedding dimensions changed")
        fresh.append((key, row["id"], _digest(row["content"]), json.dumps(value, allow_nan=False)))
    await admit()
    check()
    with g.authorized_publication(epoch, ACTIONS):
        with closing(store.connect()) as db, db:
            db.execute("PRAGMA busy_timeout=100")
            db.execute("BEGIN IMMEDIATE")
            if snapshot(store, db) != rows or _cached(db, key, window) != cached:
                raise ValueError("Memory or cache changed; retry refresh")
            if fresh and not cached:
                count = db.execute("SELECT count(DISTINCT space) FROM routed_memory_vectors").fetchone()[0]
                if count >= max_spaces:
                    raise ValueError("Vector space limit; clear disposable cache explicitly")
            obsolete = set(cached) - valid
            db.executemany("DELETE FROM routed_memory_vectors WHERE space=? AND memory_id=?",
                           [(key, item) for item in sorted(obsolete)])
            db.executemany("INSERT INTO routed_memory_vectors VALUES (?,?,?,?)", fresh)
    return {"space": key, "dimensions": dimensions, "window": window, "prefix_chars": prefix,
            "eligible": len(rows), "indexed": len(valid) + len(fresh), "reused": len(valid),
            "processed": len(fresh), "removed": len(obsolete),
            "remaining": len(missing) - len(fresh), "preserved_other_spaces": True}
