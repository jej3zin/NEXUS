"""Durable *consent*, not bearer authority, for a reviewed text-only Dot.

Only an independent, explicitly provisioned shared Guardian may attest consent.
Application metadata alone is never authority. Its rollback can lose consent,
but cannot restore an independently revoked or STOP-invalidated consent.
"""
from contextlib import closing
from hashlib import sha256
import json
import os
import sqlite3
import stat
from secrets import token_hex
from time import monotonic

MAX_RULES = 64
MAX_DESCRIPTOR = 2048
CREATE = "dot.permission.persist."
REVOKE = "dot.permission.revoke."


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _profile(guardian, store):
    if not guardian.shared_control or store is None:
        raise PermissionError("Independent Guardian required")
    guardian._check_shared_identity()
    path = store.path
    if (not path.is_absolute() or path.resolve(strict=True) != path
            or path.parent.is_relative_to(guardian.path.parent)
            or guardian.path.parent.is_relative_to(path.parent)):
        raise PermissionError("Independent application profile required")
    info, parent = path.lstat(), path.parent.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or info.st_nlink != 1
            or not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid()
            or parent.st_mode & 0o077):
        raise PermissionError("Unsafe application profile")
    # Ordinary restart preserves identity. New/restored/release-specific DB
    # paths or inodes require a fresh grant even if revisions coincide.
    return sha256(_canonical([str(path), info.st_dev, info.st_ino,
                              str(guardian.path), *guardian._shared_identity]).encode()).hexdigest()


def available(guardian, store):
    try:
        _profile(guardian, store)
        guardian.stop_generation()
        return not guardian.status()["stopped"]
    except (OSError, ValueError, PermissionError, sqlite3.Error):
        return False


def _scope(binding):
    from nexus.dot_dispatch import SCOPE_FIELDS, validate_binding
    validate_binding(binding)
    if "project_ref" in binding or binding["skill"] is not None:
        raise PermissionError("Durable consent cannot authorize a Skill")
    return {k: binding[k] for k in SCOPE_FIELDS - {"guardian_epoch"}}


def _descriptor(guardian, store, key, binding):
    return {"id": key, "profile": _profile(guardian, store),
            "generation": guardian.stop_generation(), "scope": _scope(binding)}


def _creation(key, raw):
    return CREATE + key + "." + sha256(raw.encode()).hexdigest()


def _ledger_read(guardian, key, raw, audit_id):
    guardian._check_shared_identity()
    deadline = monotonic() + 0.15
    with closing(sqlite3.connect(guardian.path.as_uri()+"?mode=ro", uri=True, timeout=0.15)) as db:
        db.execute("PRAGMA query_only=ON")
        db.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
        db.execute("BEGIN")
        created = db.execute("SELECT action,decision FROM guardian_audit WHERE id=?", (audit_id,)).fetchone()
        revoked = db.execute("SELECT 1 FROM guardian_audit WHERE id>? AND action=? AND decision='allow' LIMIT 1",
                             (audit_id, REVOKE+key)).fetchone()
    guardian._check_shared_identity()
    return created == (_creation(key, raw), "allow") and revoked is None


def _ledger_write(guardian, action):
    guardian._check_shared_identity()
    with closing(sqlite3.connect(guardian.path.as_uri()+"?mode=rw", uri=True, timeout=0.15)) as db, db:
        if db.execute("PRAGMA synchronous").fetchone()[0] < 2:
            raise PermissionError("Durable Guardian audit unavailable")
        event = guardian._audit(db, action, "allow")
    guardian._check_shared_identity()
    return event


def _rows(store, key=None):
    with closing(store.connect()) as db:
        if key is not None:
            return db.execute("SELECT id,descriptor,audit_id FROM agent_dot_permissions WHERE id=?", (key,)).fetchall()
        result = db.execute("SELECT id,descriptor,audit_id FROM agent_dot_permissions LIMIT ?", (MAX_RULES+1,)).fetchall()
    if len(result) > MAX_RULES:
        raise ValueError("Durable permission capacity exceeded")
    return result


def _valid(guardian, store, row):
    from nexus.dot_dispatch import TOKEN, validate_binding
    key, raw, audit_id = tuple(row)
    if (not isinstance(key,str) or not TOKEN.fullmatch(key) or not isinstance(raw,str)
            or len(raw) > MAX_DESCRIPTOR or type(audit_id) is not int or audit_id < 1):
        raise ValueError("Invalid durable permission record")
    value = json.loads(raw)
    if (not isinstance(value,dict) or set(value) != {"id","profile","generation","scope"}
            or _canonical(value) != raw or value["id"] != key
            or type(value["generation"]) is not int or value["generation"] < 0
            or not isinstance(value["scope"],dict) or "guardian_epoch" in value["scope"]):
        raise ValueError("Invalid durable permission descriptor")
    binding = {**value["scope"], "guardian_epoch":guardian.epoch,
               "guardian_instance":guardian.instance,"review_id":key,"permission_id":key}
    validate_binding(binding)
    if value["scope"] != _scope(binding):
        raise ValueError("Invalid scope fields")
    if (guardian.status()["stopped"] or value["profile"] != _profile(guardian,store)
            or value["generation"] != guardian.stop_generation()
            or not _ledger_read(guardian,key,raw,audit_id)):
        return None
    if guardian.status()["stopped"] or value["generation"] != guardian.stop_generation():
        return None
    return {"id":key, **value["scope"], "guardian_epoch":guardian.epoch, "persistent":True}


def list_rules(guardian, store):
    if not guardian.shared_control or store is None:
        return []
    try:
        _profile(guardian, store)
        if guardian.status()["stopped"]:
            return []
        deadline = monotonic()+2
        result = []
        for row in _rows(store):
            if monotonic() >= deadline:
                raise PermissionError("Durable permission inspection budget exceeded")
            value = _valid(guardian,store,row)
            if value is not None:
                result.append(value)
        return result
    except (sqlite3.Error, OSError, ValueError) as exc:
        raise PermissionError("Durable permission inspection unavailable") from exc


def issue(guardian, store, binding):
    """Caller holds the existing Guardian publication lease (including flock)."""
    from nexus.dot_dispatch import PERMISSION_ACTIONS
    try:
        if not available(guardian,store) or binding["guardian_instance"] != guardian.instance or binding["guardian_epoch"] != guardian.epoch:
            raise PermissionError("Durable consent unavailable")
        for action in PERMISSION_ACTIONS:
            guardian.require(action)
        scope = _scope(binding)
        rows = _rows(store)
        inactive = []
        deadline = monotonic()+2
        for row in rows:
            if monotonic() >= deadline:
                raise PermissionError("Durable permission admission budget exceeded")
            active = _valid(guardian,store,row)
            if active is None:
                inactive.append(row["id"])
            elif {k:active[k] for k in scope} == scope:
                raise ValueError("Durable consent already exists")
        if len(rows)-len(inactive) >= MAX_RULES:
            raise ValueError("Durable permission capacity")
        key = token_hex(16)
        raw = _canonical(_descriptor(guardian,store,key,binding))
        if len(raw)>MAX_DESCRIPTOR:
            raise ValueError("Durable permission record too large")
        # A crash between the independent audit and metadata insert leaves an
        # inert audit event, never a metadata-only grant.
        audit_id = _ledger_write(guardian,_creation(key,raw))
        with closing(store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.executemany("DELETE FROM agent_dot_permissions WHERE id=?", ((item,) for item in inactive))
            db.execute("INSERT INTO agent_dot_permissions VALUES (?,?,?)",(key,raw,audit_id))
        return key
    except (sqlite3.Error,OSError) as exc:
        raise PermissionError("Durable permission persistence failed") from exc


def require(guardian, store, key, binding):
    try:
        if (not guardian.shared_control or store is None
                or guardian.instance != binding["guardian_instance"]
                or guardian.epoch != binding["guardian_epoch"]):
            raise PermissionError("Durable permission runtime changed")
        rows = _rows(store,key)
        value = _valid(guardian,store,rows[0]) if rows else None
        if value is None or any(value[k]!=v for k,v in _scope(binding).items()):
            raise PermissionError("Durable permission absent, changed or revoked")
    except (sqlite3.Error,OSError,ValueError) as exc:
        raise PermissionError("Durable permission validation unavailable") from exc


def revoke_under_lease(guardian, store, key):
    # Revocation uses the independent audit before deleting metadata. A
    # crash or restored application snapshot cannot negate that event.
    from nexus.dot_dispatch import TOKEN
    if not isinstance(key,str) or not TOKEN.fullmatch(key):
        raise ValueError("Invalid durable permission identity")
    _profile(guardian,store)
    rows = _rows(store,key)
    if not rows:
        # Even if application metadata was lost, the independent Guardian
        # can revoke a known consent ID. No metadata is required to deny it.
        deadline = monotonic()+0.15
        with closing(sqlite3.connect(guardian.path.as_uri()+"?mode=ro",uri=True,timeout=0.15)) as db:
            db.set_progress_handler(lambda: int(monotonic()>=deadline),1000)
            found = db.execute("SELECT 1 FROM guardian_audit WHERE action LIKE ? AND decision='allow' LIMIT 1",
                               (CREATE+key+".%",)).fetchone()
        if found is None:
            return False
    _ledger_write(guardian,REVOKE+key)
    with closing(store.connect()) as db, db:
        db.execute("DELETE FROM agent_dot_permissions WHERE id=?", (key,))
    return True


def revoke(guardian, store, key):
    if not guardian.shared_control or store is None:
        return False
    try:
        # Same cross-process control lease as publication and STOP.
        with guardian.lock, guardian._control_lock, guardian._shared_control():
            guardian.require("guardian.read")
            return revoke_under_lease(guardian,store,key)
    except (sqlite3.Error,OSError,ValueError) as exc:
        raise PermissionError("Durable revocation could not be confirmed; use STOP") from exc
