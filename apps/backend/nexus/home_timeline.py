"""Read-only, bounded timeline from authoritative local records."""
from contextlib import closing
import asyncio
from datetime import datetime, timedelta, timezone
import sqlite3
from fastapi import APIRouter, HTTPException, Query, Request
from nexus.intelligence import authorize
from nexus.selfdev_startup_bridge import request_reports
from nexus.selfdev_startup_timeline import startup_timeline, combine_events

router = APIRouter(prefix="/api/v1/home")

# Fixed statements; never return memory contents, proposal bodies or credentials.
QUERIES = (
    ("memory", "SELECT id, created_at, 'created', source FROM memories WHERE julianday(created_at) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(created_at) DESC LIMIT ?"),
    ("learning", "SELECT id, created_at, 'proposed', source FROM learning_proposals WHERE julianday(created_at) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(created_at) DESC LIMIT ?"),
    ("learning-review", "SELECT id, reviewed_at, state, 'review' FROM learning_proposals WHERE julianday(reviewed_at) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(reviewed_at) DESC LIMIT ?"),
    ("project", "SELECT id, timestamp, action, 'project' FROM strategic_events WHERE julianday(timestamp) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(timestamp) DESC LIMIT ?"),
    ("skill", "SELECT id, timestamp, action, 'skill' FROM skill_events WHERE julianday(timestamp) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(timestamp) DESC LIMIT ?"),
    ("research", "SELECT id, created_at, 'captured', 'research' FROM research_evidence WHERE julianday(created_at) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(created_at) DESC LIMIT ?"),
    ("guardian", "SELECT id, timestamp, action || ':' || decision, 'guardian' FROM guardian_audit WHERE julianday(timestamp) BETWEEN julianday(?) AND julianday(?) AND (action IN ('guardian.stop','guardian.resume','memory.write','memory.delete','learning.review','voice.capture','voice.speak','screen.capture','folder.select') OR decision!='allow') ORDER BY julianday(timestamp) DESC LIMIT ?"),
)


def recent_events(path, limit=200, now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Timeline requires timezone-aware time")
    now = now.astimezone(timezone.utc)
    limit = max(1, min(limit, 500))
    cutoff = (now - timedelta(days=7)).isoformat()
    rows = []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        for category, sql in QUERIES:
            for identifier, timestamp, action, source in db.execute(sql, (cutoff, now.isoformat(), limit)):
                try:
                    date = datetime.fromisoformat(timestamp)
                    if date.tzinfo is None or not now-timedelta(days=7) <= date <= now:
                        continue
                except (TypeError, ValueError):
                    continue
                rows.append({"id": f"{category}:{identifier}", "timestamp": date.astimezone(timezone.utc).isoformat(),
                             "category": category, "action": str(action)[:120],
                             "source": str(source)[:120]})
    rows.sort(key=lambda item: item["timestamp"], reverse=True)
    return rows[:limit]


@router.get("/timeline")
async def timeline(request: Request, limit: int = Query(200, ge=1, le=500)):
    await asyncio.to_thread(authorize, request, "guardian.read")
    try:
        events = await asyncio.to_thread(recent_events, request.app.state.db, limit)
    except (sqlite3.Error, OSError):
        raise HTTPException(503, "Local timeline unavailable")
    summary, startup = startup_timeline(await request_reports())
    return {"days": 7, "events": combine_events(events, startup, limit),
            "startup_validation": summary}
