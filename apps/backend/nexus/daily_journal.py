"""Explicit evidence-only daily summaries for the authenticated local installation."""
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import sqlite3
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool


from nexus.workspace_collections import check_epoch, connection, guard

router = APIRouter(prefix="/api/v1/agenda/journal")
CATEGORIES = ("project", "learning", "learning-review", "benchmark")
LIMIT = 100
KEEP_DAYS = 30
MAX_ENTRIES = 64
Sha = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Day(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: date
    zone: str = Field(min_length=1, max_length=100)


class Save(Day):
    preview_digest: Sha
    confirmed: StrictBool


class Forget(Day):
    removal_digest: Sha
    entry_id: Sha
    confirmed: StrictBool


def clock():
    return datetime.now(timezone.utc)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def period(selection, at):
    try:
        zone = ZoneInfo(selection.zone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise HTTPException(422, "Unknown journal time zone") from error
    today = at.astimezone(zone).date()
    if not today - timedelta(days=KEEP_DAYS - 1) <= selection.day <= today:
        raise HTTPException(422, "Day is outside journal retention")
    start = datetime.combine(selection.day, time.min, zone).astimezone(timezone.utc)
    end = datetime.combine(selection.day + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    if end <= start:
        raise HTTPException(422, "Civil day did not occur in this zone")
    return start, end


def retention(db, at):
    db.execute("DELETE FROM daily_journals WHERE expires_at <= ?", (at.isoformat(),))


def startup_retention(path):
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        at = clock()
        if db.execute("SELECT 1 FROM daily_journals WHERE expires_at <= ? LIMIT 1", (at.isoformat(),)).fetchone():
            retention(db, at)
        else:
            db.rollback()



SOURCES = {
    "project": ("projects.read", "strategic_events", "id",
                "timestamp", "action", "'project'"),
    "learning": ("learning.read", "learning_proposals", "id",
                 "created_at", "'proposed'", "source"),
    "learning-review": ("learning.read", "learning_proposals", "id",
                        "reviewed_at", "state", "'review'"),
    "benchmark": ("agents.read", "specialist_evaluations", "id",
                  "timestamp", "'recorded'", "'benchmark'"),
}

def source_events(db, category, start, end, limit, *, include_end=False):
    _, table, ident, stamp, action, source = SOURCES[category]
    # SQLite rounds Julian days to milliseconds. Read a millisecond margin, then
    # use Python's exact instants for inclusive and exclusive boundary handling.
    # Applying LIMIT only after filtering also avoids losing events at midnight.
    sql = f"""SELECT {ident},{stamp},{action},{source} FROM {table}
              WHERE julianday({stamp}) BETWEEN julianday(?) AND julianday(?)

              ORDER BY julianday({stamp}) DESC,{ident} DESC"""
    margin = timedelta(milliseconds=1)
    rows = []
    for identifier, timestamp, event, origin in db.execute(sql, ((start-margin).isoformat(), (end+margin).isoformat())):
        try:
            instant = datetime.fromisoformat(timestamp)
            if instant.tzinfo is None or instant < start or instant > end or (not include_end and instant == end):
                continue
        except (TypeError, ValueError):
            continue
        rows.append({"id": f"{category}:{identifier}", "timestamp": instant.astimezone(timezone.utc).isoformat(),
                     "category": category, "action": str(event)[:120], "source": str(origin)[:120]})
        if len(rows) == limit:
            break
    return rows



def collect(db, selection, at):
    start, end = period(selection, at)
    # Current civil day is live. A completed day can be saved after human review.
    summary = []
    for category in CATEGORIES:
        rows = source_events(db, category, start, min(at, end), LIMIT + 1, include_end=at < end)
        retained = rows[:LIMIT]
        # Fingerprints cover authoritative event metadata. No body, source label,
        # identifier or model output is returned to the desktop or persisted here.
        proof = [(item["id"], item["timestamp"], item["action"]) for item in retained]
        summary.append({"category": category, "count": len(retained), "truncated": len(rows) > LIMIT,
                        "sha256": digest(proof)})
    return {"day": selection.day.isoformat(), "zone": selection.zone,
            "complete": at >= end, "sources": summary, "unavailable": ["developer"]}


def access(guardian, write=False):
    epoch = guardian.epoch
    for action in ("agenda.read", "guardian.read", "projects.read", "learning.read", "agents.read"):
        guard(guardian, action)
    if write:
        guard(guardian, "agenda.write")
    check_epoch(guardian, epoch)
    return epoch


def stored(db, body):
    return db.execute("SELECT entry_id,summary,created_at,expires_at FROM daily_journals WHERE day=? AND zone=?",
                      (body.day.isoformat(), body.zone)).fetchone()


def generation(db):
    return db.execute("SELECT generation FROM daily_journal_control WHERE id=1").fetchone()[0]


def preview_digest(summary, entry_id, epoch, session, generation):
    return digest([summary, entry_id, epoch, session, generation])


@router.post("/preview")
def preview_day(body: Day, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock, closing(connection(request)) as db, db:
        epoch = access(guardian)
        db.execute("BEGIN")
        at = clock()
        summary = collect(db, body, at)
        entry = stored(db, body)
        entry_id = entry[0] if entry else None
        result = {"summary": summary, "preview_digest": preview_digest(summary, entry_id, epoch, request.app.state.journal_session, generation(db)),
                  "saved": None if not entry else {"entry_id": entry_id, "removal_digest": digest([entry_id, epoch, request.app.state.journal_session]), "created_at": entry[2], "expires_at": entry[3],
                                                  "current": digest(json.loads(entry[1])) == digest(summary)}}
        check_epoch(guardian, epoch)
        return result


@router.post("/save")
def save_day(body: Save, request: Request):
    if not body.confirmed:
        raise HTTPException(403, "Explicit daily review required")
    guardian = request.app.state.core.guardian
    with guardian.lock, closing(connection(request)) as db, db:
        epoch = access(guardian, write=True)
        db.execute("BEGIN IMMEDIATE")
        at = clock()
        retention(db, at)
        summary = collect(db, body, at)
        if not summary["complete"]:
            raise HTTPException(409, "Review the finished civil day before saving")
        entry = stored(db, body)
        session = request.app.state.journal_session
        valid = {preview_digest(summary, entry[0] if entry else None, epoch, session, generation(db))}
        # A retry of the first save can only return an already identical snapshot.
        if entry and json.loads(entry[1]) == summary:
            valid.add(preview_digest(summary, None, epoch, session, generation(db)))
        if body.preview_digest not in valid:
            raise HTTPException(409, "Journal sources or review changed")
        if entry:
            if json.loads(entry[1]) != summary:
                raise HTTPException(409, "Remove the saved snapshot before replacing it")
            publish(db, guardian, epoch)
            return {"entry_id": entry[0], "created": False}
        if db.execute("SELECT count(*) FROM daily_journals").fetchone()[0] >= MAX_ENTRIES:
            raise HTTPException(409, "Journal capacity reached")
        expiry_date = body.day + timedelta(days=KEEP_DAYS)
        expires = datetime.combine(expiry_date, time.min, ZoneInfo(body.zone)).astimezone(timezone.utc)
        entry_id = digest([summary, at.isoformat(), session])
        db.execute("INSERT INTO daily_journals VALUES (?,?,?,?,?,?)", (
            body.day.isoformat(), body.zone, entry_id, json.dumps(summary), at.isoformat(), expires.isoformat()))
        publish(db, guardian, epoch)
        return {"entry_id": entry_id, "created": True}


@router.post("/forget")
def forget_day(body: Forget, request: Request):
    if not body.confirmed:
        raise HTTPException(403, "Explicit removal required")
    guardian = request.app.state.core.guardian
    with guardian.lock, closing(connection(request)) as db, db:
        epoch = guardian.epoch
        guard(guardian, "agenda.write")
        db.execute("BEGIN IMMEDIATE")
        if body.removal_digest != digest([body.entry_id, epoch, request.app.state.journal_session]):
            raise HTTPException(409, "Review the current entry before removing it")
        if not db.execute("DELETE FROM daily_journals WHERE day=? AND zone=? AND entry_id=?",
                          (body.day.isoformat(), body.zone, body.entry_id)).rowcount:
            raise HTTPException(409, "Daily snapshot changed")
        db.execute("UPDATE daily_journal_control SET generation=generation+1 WHERE id=1")
        publish(db, guardian, epoch, removal=True)
        return {"removed": True}


def publish(db, guardian, epoch, removal=False):
    actions = ("agenda.write",) if removal else (
        "agenda.read", "agenda.write", "guardian.read",
        "projects.read", "learning.read", "agents.read"
    )
    try:
        with guardian.authorized_publication(epoch, actions):
            db.commit()
    except PermissionError as error:
        raise HTTPException(403, "Journal publication revoked") from error
