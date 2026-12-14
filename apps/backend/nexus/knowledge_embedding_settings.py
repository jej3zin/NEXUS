"""Persistent embedding preference, not inference authorization."""
from contextlib import closing
import json
import re

DDL = (
    """CREATE TABLE IF NOT EXISTS knowledge_embedding_settings (
        id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL
        CHECK(revision BETWEEN 1 AND 2147483647), preference TEXT)""",
)
READ = ("models.read",)
WRITE = ("models.read", "models.configure")
MAX_REVISION = 2147483647


def normalize(value):
    if not isinstance(value, dict) or set(value) != {"provider", "model", "digest", "context_tokens"}:
        raise ValueError("Invalid embedding preference")
    provider, name, digest, context = (value[k] for k in ("provider", "model", "digest", "context_tokens"))
    if (not isinstance(provider, str) or provider not in {"ollama", "llamacpp", "localai"}
            or not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}", name)
            or ".." in name or "://" in name or name.casefold().endswith((":cloud", "-cloud"))
            or not isinstance(digest, str) or not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", digest)
            or type(context) is not int or not 256 <= context <= 1048576):
        raise ValueError("Invalid embedding preference")
    return dict(provider=provider, model=name, digest=digest.removeprefix("sha256:"), context_tokens=context)


def _epoch(g, actions):
    with g.lock:
        for action in actions:
            g.require(action)
        return g.epoch


def _current(db):
    row = db.execute("SELECT revision,preference FROM knowledge_embedding_settings WHERE id=1").fetchone()
    if row is None:
        return {"revision": 0, "preference": None}
    revision, raw = row
    if raw is not None and (not isinstance(raw, str) or len(raw) > 1024):
        raise ValueError("Invalid stored preference")
    return {"revision": revision, "preference": None if raw is None else normalize(json.loads(raw))}


def read(store, g):
    epoch = _epoch(g, READ)
    with g.authorized_publication(epoch, READ):
        with closing(store.connect()) as db:
            db.execute("PRAGMA busy_timeout=100")
            return _current(db)


def save(store, g, preference, expected_revision, confirmed):
    if confirmed is not True:
        raise PermissionError("Explicit configuration confirmation required")
    if type(expected_revision) is not int or not 0 <= expected_revision < MAX_REVISION:
        raise ValueError("Invalid preference revision")
    value = None if preference is None else normalize(preference)
    epoch = _epoch(g, WRITE)
    with g.authorized_publication(epoch, WRITE):
        with closing(store.connect()) as db, db:
            db.execute("PRAGMA busy_timeout=100")
            db.execute("BEGIN IMMEDIATE")
            current = _current(db)
            if current["revision"] != expected_revision:
                raise ValueError("Stale embedding preference")
            revision = expected_revision + 1
            db.execute("INSERT INTO knowledge_embedding_settings VALUES (1,?,?) "
                       "ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,preference=excluded.preference",
                       (revision, None if value is None else json.dumps(value, separators=(",", ":"))))
    return {"revision": revision, "preference": value}


def resolve(store, g, revision, confirmed):
    if confirmed is not True:
        raise PermissionError("Explicit inference selection required")
    if type(revision) is not int or not 1 <= revision <= MAX_REVISION:
        raise ValueError("Invalid selected revision")
    current = read(store, g)
    if current["revision"] != revision or current["preference"] is None:
        raise ValueError("Embedding preference changed or removed")
    return current["preference"]
