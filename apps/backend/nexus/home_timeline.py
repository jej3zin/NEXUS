"""Read-only, bounded timeline from authoritative local records."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import sqlite3
from fastapi import APIRouter, HTTPException, Query, Request
from nexus.intelligence import authorize
from nexus.developer_startup import recent as recent_startup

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


def recent_events(path, limit=200, now=None, *, guardian_path=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Timeline requires timezone-aware time")
    now = now.astimezone(timezone.utc)
    limit = max(1, min(limit, 500))
    cutoff = (now - timedelta(days=7)).isoformat()
    rows = []
    def collect(source_path, queries):
        with closing(sqlite3.connect(source_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
            db.execute("PRAGMA query_only=ON")
            for category, sql in queries:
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
    if guardian_path is not None and guardian_path != path:
        collect(path, tuple(query for query in QUERIES if query[0] != "guardian"))
        collect(guardian_path, tuple(query for query in QUERIES if query[0] == "guardian"))
    else:
        collect(path, QUERIES)
    rows.sort(key=lambda item: item["timestamp"], reverse=True)
    return rows[:limit]


@router.get("/timeline")
def timeline(request: Request, limit: int = Query(200, ge=1, le=500)):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "guardian.read")
        epoch = guardian.epoch
    try:
        generation = guardian.stop_generation() if guardian.shared_control else None
        events = recent_events(request.app.state.db, limit, guardian_path=guardian.path)
        if getattr(request.app.state, "release_sha", None) is not None and getattr(request.app.state, "session_mode", None) != "private":
            try:
                startup = recent_startup(request.app.state.db.parent)
            except (OSError, ValueError, TypeError, KeyError):
                startup = []  # Do not hide the rest of the security timeline.
            events.extend({"id":"developer-startup:"+row["session"], "timestamp":row["timestamp"],
                           "category":"developer-startup", "action":row["state"], "source":row["release_sha"]}
                          for row in startup)
            events.sort(key=lambda row:row["timestamp"],reverse=True)
            events = events[:limit]
        with guardian.lock:
            if guardian.shared_control and guardian.stop_generation() != generation:
                raise HTTPException(409, "Security timeline changed during inspection")
            if guardian.epoch != epoch:
                raise HTTPException(409, "Security timeline changed during inspection")
        return {"days": 7, "events": events}
    except (sqlite3.Error, OSError):
        raise HTTPException(503, "Local timeline unavailable")
