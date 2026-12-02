"""Read-only, bounded timeline from authoritative local records."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import sqlite3

from fastapi import APIRouter, HTTPException, Query, Request

from nexus.guardian import Decision

router = APIRouter(prefix="/api/v1/home")

# Every expression comes from this fixed catalog. Source content never enters the query.
SOURCES = {
    "memory": ("memory.read", "memories", "id", "created_at", "'created'", "source"),
    "learning": ("learning.read", "learning_proposals", "id", "created_at", "'proposed'", "source"),
    "learning-review": ("learning.read", "learning_proposals", "id", "reviewed_at", "state", "'review'"),
    "project": ("projects.read", "strategic_events", "id", "timestamp", "action", "'project'"),
    "skill": ("skills.read", "skill_events", "id", "timestamp", "action", "'skill'"),
    "research": ("research.read", "research_evidence", "id", "created_at", "'captured'", "'research'"),
    "guardian": ("guardian.read", "guardian_audit", "id", "timestamp", "action || ':' || decision", "'guardian'"),
    "benchmark": ("agents.read", "specialist_evaluations", "id", "timestamp", "'recorded'", "'benchmark'"),
}
TIMELINE_CATEGORIES = tuple(category for category in SOURCES if category != "benchmark")
AUDIT_EVENTS = """AND (action IN ('guardian.stop','guardian.resume','memory.write','memory.delete',
    'learning.review','voice.capture','voice.speak','screen.capture','folder.select') OR decision!='allow')"""


def source_events(db, category, start, end, limit, *, include_end=False):
    _, table, ident, stamp, action, source = SOURCES[category]
    # SQLite rounds Julian days to milliseconds. Read a millisecond margin, then
    # use Python's exact instants for inclusive and exclusive boundary handling.
    # Applying LIMIT only after filtering also avoids losing events at midnight.
    sql = f"""SELECT {ident},{stamp},{action},{source} FROM {table}
              WHERE julianday({stamp}) BETWEEN julianday(?) AND julianday(?)
              {AUDIT_EVENTS if category == "guardian" else ""}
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


def recent_events(path, limit=200, now=None, categories=TIMELINE_CATEGORIES):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Timeline requires timezone-aware time")
    now = now.astimezone(timezone.utc)
    limit = max(1, min(limit, 500))
    rows = []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        for category in categories:
            rows.extend(source_events(db, category, now - timedelta(days=7), now, limit, include_end=True))
    rows.sort(key=lambda item: (item["timestamp"], item["id"]), reverse=True)
    return rows[:limit]


@router.get("/timeline")
def timeline(request: Request, limit: int = Query(200, ge=1, le=500)):
    guardian = request.app.state.core.guardian
    try:
        with guardian.lock:
            epoch = guardian.epoch
            guardian.require("guardian.read")
            visible = [key for key in TIMELINE_CATEGORIES if guardian.policy.evaluate(SOURCES[key][0]) == Decision.ALLOW]
            for permission in sorted({SOURCES[key][0] for key in visible} - {"guardian.read"}):
                guardian.require(permission)
            events = recent_events(request.app.state.db, limit, categories=visible)
            if guardian.epoch != epoch or guardian.status()["stopped"]:
                raise PermissionError("Timeline revoked")
            return {"days": 7, "events": events}
    except PermissionError as error:
        raise HTTPException(403, "Timeline access denied") from error
    except (sqlite3.Error, OSError) as error:
        raise HTTPException(503, "Local timeline unavailable") from error
